"""Catalog and filter API routes for the Vet Lab Spec Analyzer.

Implements catalog management endpoints for analyzer specs, literature entries,
species references, and multi-criteria filtering. Also includes uncertainty
computation, cross-model comparison, and export endpoints.

Requirements covered: R3, R4, R5.1, R5.2, R5.3, R5.5, R6, R7.4, R8
"""

import io
from enum import Enum
from typing import Generator

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.orm import Session

from backend.models.database import SessionLocal
from backend.services.comparison_engine import (
    ComparisonError,
    ExportOptions,
    NoSharedAnalytesResult,
    compare_analyzers,
    export_table,
)
from backend.services.spec_catalog import (
    DuplicateEntryError,
    FilterCriteria,
    ValidationError,
    add_analyzer_spec,
    add_literature_entry,
    filter_records,
    get_analyzer_specs,
    get_species_reference,
    list_analytes_by_species,
    reset_filters,
)
from backend.services.uncertainty_analyzer import (
    CalibrationParams as UncertaintyCalibrationParams,
    CurveModel as UncertaintyCurveModel,
    FactorInput,
    InfluencingFactor,
    compute_combined_uncertainty,
    generate_sensitivity_table,
)


# =============================================================================
# Database Dependency
# =============================================================================


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that yields a database session."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


# =============================================================================
# Pydantic Request/Response Models
# =============================================================================


class AnalyteSpecCreate(BaseModel):
    """Schema for an analyte spec within an analyzer spec creation request."""

    model_config = ConfigDict(protected_namespaces=())

    analyte_name: str
    species: str
    tae_percent: float
    lod: float
    loq: float | None = None
    reportable_range_low: float
    reportable_range_high: float
    cv_percent: float | None = None
    data_source: str = "manufacturer"
    uncertainty_note: str | None = None


class AnalyzerSpecCreate(BaseModel):
    """Schema for creating a new analyzer specification."""

    model_config = ConfigDict(protected_namespaces=())

    manufacturer: str = Field(..., max_length=100)
    model_name: str = Field(..., max_length=100)
    category: str
    wavelength_nm: float = Field(..., gt=0)
    resolution_od: float = Field(..., gt=0)
    path_length_mm: float = Field(..., gt=0)
    publication_date: str  # ISO format date string
    analyte_specs: list[AnalyteSpecCreate] = Field(..., min_length=1)


class LiteratureEntryCreate(BaseModel):
    """Schema for creating a new literature entry."""

    model_config = ConfigDict(protected_namespaces=())

    analyte_name: str
    species: str
    measured_value_low: float | None = None
    measured_value_high: float | None = None
    unit: str
    authors: str
    title: str
    journal: str
    year: int
    volume: str | None = None
    pages: str | None = None
    doi: str | None = None
    sample_size: int
    breed_composition: dict | None = None
    age_range_min: float = 0.0
    age_range_max: float = 0.0
    age_unit: str = "years"
    sex_distribution: dict | None = None


class FilterRequest(BaseModel):
    """Schema for multi-criteria filter requests."""

    model_config = ConfigDict(protected_namespaces=())

    manufacturer: str | None = None
    model_name: str | None = None
    category: str | None = None
    species: str | None = None
    analyte: str | None = None
    curve_model: str | None = None
    sort_by: str | None = None
    sort_order: str = "asc"
    search_text: str | None = None


# =============================================================================
# Response Models
# =============================================================================


class AnalyteSpecResponse(BaseModel):
    """Response schema for an analyte spec."""

    model_config = ConfigDict(protected_namespaces=())

    id: int
    analyzer_id: int
    analyte_name: str
    species: str
    tae_percent: float
    lod: float
    loq: float | None = None
    reportable_range_low: float
    reportable_range_high: float
    cv_percent: float | None = None
    data_source: str
    uncertainty_note: str | None = None


class AnalyzerSpecResponse(BaseModel):
    """Response schema for an analyzer spec."""

    model_config = ConfigDict(protected_namespaces=())

    id: int
    manufacturer: str
    model_name: str
    category: str
    wavelength_nm: float
    resolution_od: float
    path_length_mm: float
    publication_date: str
    analyte_specs: list[AnalyteSpecResponse] = []


class SpeciesReferenceResponse(BaseModel):
    """Response schema for a species reference lookup."""

    available: bool
    analyte_name: str = ""
    species: str = ""
    reference_interval_low: float = 0.0
    reference_interval_high: float = 0.0
    cutoff_value: float | None = None
    clinical_range_low: float = 0.0
    clinical_range_high: float = 0.0
    unit: str = ""
    requires_species_specific_cal: bool = False
    clinical_tea_goal: float | None = None
    tea_source: str | None = None
    optimal_wavelength_nm: float | None = None
    message: str | None = None


class FilteredRecordResponse(BaseModel):
    """Response schema for a filtered record."""

    model_config = ConfigDict(protected_namespaces=())

    analyte_spec_id: int
    analyzer_id: int
    manufacturer: str
    model_name: str
    category: str
    analyte_name: str
    species: str
    tae_percent: float
    lod: float
    loq: float | None = None
    reportable_range_low: float
    reportable_range_high: float
    cv_percent: float | None = None
    data_source: str
    uncertainty_note: str | None = None


class FilterResultResponse(BaseModel):
    """Response schema for filter results."""

    records: list[FilteredRecordResponse]
    total_count: int
    empty_message: str | None = None


class LiteratureEntryResponse(BaseModel):
    """Response schema for a created literature entry."""

    model_config = ConfigDict(protected_namespaces=())

    id: int
    analyte_name: str
    species: str
    measured_value_low: float | None = None
    measured_value_high: float | None = None
    unit: str
    authors: str
    title: str
    journal: str
    year: int
    volume: str | None = None
    pages: str | None = None
    doi: str | None = None
    sample_size: int
    breed_composition: dict | None = None
    age_range_min: float
    age_range_max: float
    age_unit: str
    sex_distribution: dict | None = None
    source_type: str


# =============================================================================
# Router
# =============================================================================

router = APIRouter(prefix="/api/catalog", tags=["catalog"])

# Standalone app for backward compat with tests that import `app` from here.
# In production, `backend.main:app` includes all routers.
from fastapi import FastAPI as _FastAPI
from fastapi.middleware.cors import CORSMiddleware as _CORSMiddleware
from backend.config import API_TITLE, API_VERSION, CORS_ORIGINS
from backend.services.baseline_calculator import (
    CalibrationParams,
    CurveModel,
    InsufficientDataError,
    OpticalResolutionError,
    compute_baseline,
    fit_all_models,
    recommend_model,
)
import numpy as np


# --- Baseline/Curve-fit Pydantic models (for standalone app) ---

class BaselineRequest(BaseModel):
    """Schema for baseline computation request."""

    model_config = ConfigDict(protected_namespaces=())

    optical_resolution: float = Field(..., ge=0.001, le=0.1)
    analyte: str = Field(..., min_length=1)
    species: str = Field(..., pattern=r"^(Dog|Cat|Horse|Avian)$")
    calibration_slope: float | None = None
    calibration_intercept: float | None = None
    calibration_quadratic_coefficient: float | None = None
    curve_model: str = "linear"
    clinical_range_low: float | None = None
    clinical_range_high: float | None = None


class BaselineResponse(BaseModel):
    """Schema for baseline computation response."""

    analyte: str
    species: str
    minimum_slope: float
    lod: float
    max_concentration: float
    reportable_range: list[float]
    min_tae_percent: float
    optical_resolution: float
    curve_model: str
    flag_low_slope: bool


class CurveFitRequest(BaseModel):
    """Schema for curve fitting request."""

    analyte: str
    species: str
    concentrations: list[float] = Field(..., min_length=4)
    od_values: list[float] = Field(..., min_length=4)


class CurveFitResultResponse(BaseModel):
    """Schema for a single curve fit result."""

    model_config = ConfigDict(protected_namespaces=())

    model: str
    coefficients: list[float]
    r_squared: float
    residuals: list[float]


class CurveFitRecommendResponse(BaseModel):
    """Schema for curve fit recommendation response."""

    model_config = ConfigDict(protected_namespaces=())

    recommended: CurveFitResultResponse | None
    all_results: list[CurveFitResultResponse]
    message: str


app = _FastAPI(title=API_TITLE, version=API_VERSION)
app.add_middleware(
    _CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.post("/api/baseline/compute", response_model=BaselineResponse)
def compute_baseline_endpoint(payload: BaselineRequest):
    """Compute baseline specification for a given analyte/species."""
    try:
        curve_model_enum = CurveModel(payload.curve_model)
    except ValueError:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid curve_model: '{payload.curve_model}'. "
            "Must be one of: linear, quadratic, logarithmic",
        )

    slope = payload.calibration_slope if payload.calibration_slope is not None else 0.1
    intercept = payload.calibration_intercept if payload.calibration_intercept is not None else 0.0
    quadratic = (
        payload.calibration_quadratic_coefficient
        if payload.calibration_quadratic_coefficient is not None
        else 0.0
    )

    coefficients = [slope, intercept]
    if curve_model_enum == CurveModel.QUADRATIC:
        coefficients = [quadratic, slope, intercept]

    calibration_params = CalibrationParams(
        model=curve_model_enum,
        coefficients=coefficients,
    )

    clinical_range_low = payload.clinical_range_low if payload.clinical_range_low is not None else 1.0
    clinical_range_high = payload.clinical_range_high if payload.clinical_range_high is not None else 10.0

    try:
        result = compute_baseline(
            optical_resolution=payload.optical_resolution,
            calibration_params=calibration_params,
            species=payload.species,
            analyte=payload.analyte,
            clinical_range=(clinical_range_low, clinical_range_high),
        )
    except OpticalResolutionError as e:
        raise HTTPException(status_code=422, detail=str(e))

    return BaselineResponse(
        analyte=result.analyte,
        species=result.species,
        minimum_slope=result.minimum_slope,
        lod=result.lod,
        max_concentration=result.max_concentration,
        reportable_range=list(result.reportable_range),
        min_tae_percent=result.min_tae_percent,
        optical_resolution=result.optical_resolution,
        curve_model=result.curve_model.value,
        flag_low_slope=result.flag_low_slope,
    )


@app.post("/api/curve-fit", response_model=list[CurveFitResultResponse])
def curve_fit_endpoint(payload: CurveFitRequest):
    """Fit all supported curve models to concentration-OD data."""
    if len(payload.concentrations) != len(payload.od_values):
        raise HTTPException(
            status_code=422,
            detail="concentrations and od_values must have the same length",
        )

    concentrations = np.array(payload.concentrations)
    od_values = np.array(payload.od_values)

    try:
        results = fit_all_models(concentrations, od_values)
    except InsufficientDataError as e:
        raise HTTPException(status_code=422, detail=str(e))

    return [
        CurveFitResultResponse(
            model=r.model.value,
            coefficients=r.coefficients,
            r_squared=r.r_squared,
            residuals=r.residuals.tolist(),
        )
        for r in results
    ]


@app.post("/api/curve-fit/recommend", response_model=CurveFitRecommendResponse)
def curve_fit_recommend_endpoint(payload: CurveFitRequest):
    """Recommend the best curve model for the given data."""
    if len(payload.concentrations) != len(payload.od_values):
        raise HTTPException(
            status_code=422,
            detail="concentrations and od_values must have the same length",
        )

    concentrations = np.array(payload.concentrations)
    od_values = np.array(payload.od_values)

    try:
        all_results = fit_all_models(concentrations, od_values)
    except InsufficientDataError as e:
        raise HTTPException(status_code=422, detail=str(e))

    recommended = recommend_model(all_results)

    all_responses = [
        CurveFitResultResponse(
            model=r.model.value,
            coefficients=r.coefficients,
            r_squared=r.r_squared,
            residuals=r.residuals.tolist(),
        )
        for r in all_results
    ]

    if recommended is not None:
        rec_response = CurveFitResultResponse(
            model=recommended.model.value,
            coefficients=recommended.coefficients,
            r_squared=recommended.r_squared,
            residuals=recommended.residuals.tolist(),
        )
        message = (
            f"Recommended model: {recommended.model.value} "
            f"(R² = {recommended.r_squared:.6f})"
        )
    else:
        rec_response = None
        message = (
            "No model achieved R² >= 0.995. Consider using a piecewise "
            "multi-segment model with up to 4 segments."
        )

    return CurveFitRecommendResponse(
        recommended=rec_response,
        all_results=all_responses,
        message=message,
    )


# =============================================================================
# Catalog Endpoints
# =============================================================================


@router.get("/analytes", response_model=list[SpeciesReferenceResponse])
def get_analytes_by_species(
    species: str = Query(..., description="Species name (Dog, Cat, Horse, Avian)"),
    db: Session = Depends(get_db),
):
    """Get all analytes with reference data for a given species.

    Returns species-filtered analytes with reference intervals and clinical ranges.
    """
    result = list_analytes_by_species(db, species)

    # If result is UnavailableReference, return 404
    if hasattr(result, "message"):
        raise HTTPException(status_code=404, detail=result.message)

    return [
        SpeciesReferenceResponse(
            available=r.available,
            analyte_name=r.analyte_name,
            species=r.species,
            reference_interval_low=r.reference_interval_low,
            reference_interval_high=r.reference_interval_high,
            cutoff_value=r.cutoff_value,
            clinical_range_low=r.clinical_range_low,
            clinical_range_high=r.clinical_range_high,
            unit=r.unit,
            requires_species_specific_cal=r.requires_species_specific_cal,
            clinical_tea_goal=r.clinical_tea_goal,
            tea_source=r.tea_source,
            optimal_wavelength_nm=r.optimal_wavelength_nm,
        )
        for r in result
    ]


@router.get("/analyzers", response_model=list[AnalyzerSpecResponse])
def get_all_analyzer_specs(db: Session = Depends(get_db)):
    """Get all stored analyzer specifications."""
    specs = get_analyzer_specs(session=db)

    return [
        AnalyzerSpecResponse(
            id=spec.id,
            manufacturer=spec.manufacturer,
            model_name=spec.model_name,
            category=spec.category.value,
            wavelength_nm=spec.wavelength_nm,
            resolution_od=spec.resolution_od,
            path_length_mm=spec.path_length_mm,
            publication_date=spec.publication_date.isoformat(),
            analyte_specs=[
                AnalyteSpecResponse(
                    id=a.id,
                    analyzer_id=a.analyzer_id,
                    analyte_name=a.analyte_name,
                    species=a.species.value,
                    tae_percent=a.tae_percent,
                    lod=a.lod,
                    loq=a.loq,
                    reportable_range_low=a.reportable_range_low,
                    reportable_range_high=a.reportable_range_high,
                    cv_percent=a.cv_percent,
                    data_source=a.data_source.value,
                    uncertainty_note=a.uncertainty_note,
                )
                for a in spec.analyte_specs
            ],
        )
        for spec in specs
    ]


@router.post("/analyzers", response_model=AnalyzerSpecResponse, status_code=201)
def create_analyzer_spec(
    payload: AnalyzerSpecCreate,
    db: Session = Depends(get_db),
):
    """Create a new analyzer specification.

    Validates that at least one analyte with TAE, LoD, and reportable range is included.
    Returns 422 for validation errors.
    """
    data = {
        "manufacturer": payload.manufacturer,
        "model_name": payload.model_name,
        "category": payload.category,
        "wavelength_nm": payload.wavelength_nm,
        "resolution_od": payload.resolution_od,
        "path_length_mm": payload.path_length_mm,
        "publication_date": payload.publication_date,
        "analyte_specs": [a.model_dump() for a in payload.analyte_specs],
    }

    try:
        spec = add_analyzer_spec(data, session=db)
    except ValidationError as e:
        raise HTTPException(status_code=422, detail=e.message)

    return AnalyzerSpecResponse(
        id=spec.id,
        manufacturer=spec.manufacturer,
        model_name=spec.model_name,
        category=spec.category.value,
        wavelength_nm=spec.wavelength_nm,
        resolution_od=spec.resolution_od,
        path_length_mm=spec.path_length_mm,
        publication_date=spec.publication_date.isoformat(),
        analyte_specs=[
            AnalyteSpecResponse(
                id=a.id,
                analyzer_id=a.analyzer_id,
                analyte_name=a.analyte_name,
                species=a.species.value,
                tae_percent=a.tae_percent,
                lod=a.lod,
                loq=a.loq,
                reportable_range_low=a.reportable_range_low,
                reportable_range_high=a.reportable_range_high,
                cv_percent=a.cv_percent,
                data_source=a.data_source.value,
                uncertainty_note=a.uncertainty_note,
            )
            for a in spec.analyte_specs
        ],
    )


@router.post("/literature", response_model=LiteratureEntryResponse, status_code=201)
def create_literature_entry(
    payload: LiteratureEntryCreate,
    db: Session = Depends(get_db),
):
    """Create a new literature entry.

    Validates mandatory fields and checks for duplicate entries.
    Returns 422 for validation errors, 409 for duplicate entries.
    """
    data = payload.model_dump()

    try:
        entry = add_literature_entry(data, session=db)
    except ValidationError as e:
        raise HTTPException(status_code=422, detail=e.message)
    except DuplicateEntryError as e:
        raise HTTPException(status_code=409, detail=e.message)

    return LiteratureEntryResponse(
        id=entry.id,
        analyte_name=entry.analyte_name,
        species=entry.species.value,
        measured_value_low=entry.measured_value_low,
        measured_value_high=entry.measured_value_high,
        unit=entry.unit,
        authors=entry.authors,
        title=entry.title,
        journal=entry.journal,
        year=entry.year,
        volume=entry.volume,
        pages=entry.pages,
        doi=entry.doi,
        sample_size=entry.sample_size,
        breed_composition=entry.breed_composition,
        age_range_min=entry.age_range_min,
        age_range_max=entry.age_range_max,
        age_unit=entry.age_unit,
        sex_distribution=entry.sex_distribution,
        source_type=entry.source_type,
    )


@router.post("/filter", response_model=FilterResultResponse)
def filter_catalog(
    payload: FilterRequest,
    db: Session = Depends(get_db),
):
    """Filter catalog records using AND-logic multi-criteria filtering.

    Supports filtering by manufacturer, model, category, species, analyte,
    curve_model, and case-insensitive substring search on analyte name.
    """
    criteria = FilterCriteria(
        manufacturer=payload.manufacturer,
        model=payload.model_name,
        category=payload.category,
        species=payload.species,
        analyte=payload.analyte,
        curve_model=payload.curve_model,
        sort_by=payload.sort_by,
        sort_order=payload.sort_order,
        search_text=payload.search_text,
    )

    result = filter_records(criteria, session=db)

    return FilterResultResponse(
        records=[
            FilteredRecordResponse(
                analyte_spec_id=r.analyte_spec_id,
                analyzer_id=r.analyzer_id,
                manufacturer=r.manufacturer,
                model_name=r.model_name,
                category=r.category,
                analyte_name=r.analyte_name,
                species=r.species,
                tae_percent=r.tae_percent,
                lod=r.lod,
                loq=r.loq,
                reportable_range_low=r.reportable_range_low,
                reportable_range_high=r.reportable_range_high,
                cv_percent=r.cv_percent,
                data_source=r.data_source,
                uncertainty_note=r.uncertainty_note,
            )
            for r in result.records
        ],
        total_count=result.total_count,
        empty_message=result.empty_message,
    )


@router.post("/filter/reset", response_model=FilterResultResponse)
def reset_catalog_filters(db: Session = Depends(get_db)):
    """Reset all active filters and return the full unfiltered dataset."""
    result = reset_filters(session=db)

    return FilterResultResponse(
        records=[
            FilteredRecordResponse(
                analyte_spec_id=r.analyte_spec_id,
                analyzer_id=r.analyzer_id,
                manufacturer=r.manufacturer,
                model_name=r.model_name,
                category=r.category,
                analyte_name=r.analyte_name,
                species=r.species,
                tae_percent=r.tae_percent,
                lod=r.lod,
                loq=r.loq,
                reportable_range_low=r.reportable_range_low,
                reportable_range_high=r.reportable_range_high,
                cv_percent=r.cv_percent,
                data_source=r.data_source,
                uncertainty_note=r.uncertainty_note,
            )
            for r in result.records
        ],
        total_count=result.total_count,
        empty_message=result.empty_message,
    )


@router.get("/species-references")
def get_species_references(
    species: str = Query(..., description="Species name (Dog, Cat, Horse, Avian)"),
    analyte: str | None = Query(None, description="Analyte name (e.g., ALB, BUN)"),
    db: Session = Depends(get_db),
):
    """Get species reference data.

    If analyte is specified, returns a single reference for that analyte-species combo.
    If analyte is not specified, returns all references for the species.
    """
    if analyte:
        # Single analyte lookup
        result = get_species_reference(db, species, analyte)

        if hasattr(result, "message"):
            # UnavailableReference
            return SpeciesReferenceResponse(
                available=False,
                message=result.message,
            )

        return SpeciesReferenceResponse(
            available=result.available,
            analyte_name=result.analyte_name,
            species=result.species,
            reference_interval_low=result.reference_interval_low,
            reference_interval_high=result.reference_interval_high,
            cutoff_value=result.cutoff_value,
            clinical_range_low=result.clinical_range_low,
            clinical_range_high=result.clinical_range_high,
            unit=result.unit,
            requires_species_specific_cal=result.requires_species_specific_cal,
            clinical_tea_goal=result.clinical_tea_goal,
            tea_source=result.tea_source,
            optimal_wavelength_nm=result.optimal_wavelength_nm,
        )
    else:
        # All analytes for the species
        result = list_analytes_by_species(db, species)

        if hasattr(result, "message"):
            raise HTTPException(status_code=404, detail=result.message)

        return [
            SpeciesReferenceResponse(
                available=r.available,
                analyte_name=r.analyte_name,
                species=r.species,
                reference_interval_low=r.reference_interval_low,
                reference_interval_high=r.reference_interval_high,
                cutoff_value=r.cutoff_value,
                clinical_range_low=r.clinical_range_low,
                clinical_range_high=r.clinical_range_high,
                unit=r.unit,
                requires_species_specific_cal=r.requires_species_specific_cal,
                clinical_tea_goal=r.clinical_tea_goal,
                tea_source=r.tea_source,
                optimal_wavelength_nm=r.optimal_wavelength_nm,
            )
            for r in result
        ]


# =============================================================================
# Pydantic Models - Uncertainty / Comparison / Export
# =============================================================================


class FactorInputSchema(BaseModel):
    """Schema for a single influencing factor input."""

    factor: str = Field(..., description="Factor enum value: wavelength_selection, optical_path_length, temperature_variation, reagent_stability, matrix_effects")
    value: float | None = Field(None, description="Factor value (None indicates missing data)")
    unit: str = Field("", description="Unit of measurement")
    additional_params: dict = Field(default_factory=dict, description="Additional parameters for factor computation")

    @field_validator("factor")
    @classmethod
    def validate_factor(cls, v: str) -> str:
        valid_factors = [f.value for f in InfluencingFactor]
        if v not in valid_factors:
            raise ValueError(f"Invalid factor '{v}'. Must be one of: {valid_factors}")
        return v


class UncertaintyCalibrationParamsSchema(BaseModel):
    """Schema for calibration curve parameters used in uncertainty computation."""

    model: str = Field(..., description="Curve model: linear, quadratic, or logarithmic")
    coefficients: list[float] = Field(..., description="Calibration coefficients")

    @field_validator("model")
    @classmethod
    def validate_model(cls, v: str) -> str:
        valid_models = [m.value for m in UncertaintyCurveModel]
        if v not in valid_models:
            raise ValueError(f"Invalid model '{v}'. Must be one of: {valid_models}")
        return v


class UncertaintyRequest(BaseModel):
    """Request body for POST /api/uncertainty/compute."""

    analyte: str = Field(..., min_length=1, description="Analyte name")
    species: str = Field(..., min_length=1, description="Species name")
    factors: list[FactorInputSchema] = Field(..., description="List of factor inputs")
    calibration_params: UncertaintyCalibrationParamsSchema = Field(..., description="Calibration curve parameters")


class ComparisonRequest(BaseModel):
    """Request body for POST /api/comparison/compare."""

    model_config = ConfigDict(protected_namespaces=())

    model_ids: list[int] = Field(..., min_length=2, max_length=10, description="Analyzer model IDs to compare (2-10)")
    species: str | None = Field(None, description="Optional species filter")
    analytes: list[str] | None = Field(None, description="Optional analyte name filter")
    include_baseline: bool = Field(False, description="Whether to include baseline spec as a column")
    baseline_spec: dict | None = Field(None, description="Baseline spec data when include_baseline is True")


class ExportFormatEnum(str, Enum):
    """Supported export formats."""

    csv = "csv"
    pdf = "pdf"


class ExportRequest(BaseModel):
    """Request body for POST /api/export/{format}."""

    model_config = ConfigDict(protected_namespaces=())

    model_ids: list[int] = Field(..., min_length=2, max_length=10, description="Analyzer model IDs to export")
    format: str = Field(..., description="Export format: csv or pdf")
    include_citations: bool = Field(True, description="Include citation footnotes")
    include_uncertainty_notes: bool = Field(True, description="Include uncertainty notes")
    include_computation_params: bool = Field(True, description="Include computation parameters")
    species: str | None = Field(None, description="Optional species filter for comparison")
    analytes: list[str] | None = Field(None, description="Optional analyte filter")
    include_baseline: bool = Field(False, description="Include baseline spec column")
    baseline_spec: dict | None = Field(None, description="Baseline spec data")
    computation_params: dict | None = Field(None, description="Computation parameters to include in export")

    @field_validator("format")
    @classmethod
    def validate_format(cls, v: str) -> str:
        if v not in ("csv", "pdf"):
            raise ValueError("Format must be 'csv' or 'pdf'")
        return v


# =============================================================================
# Uncertainty Endpoints
# =============================================================================


@app.post("/api/uncertainty/compute")
def compute_uncertainty(request: UncertaintyRequest):
    """Compute combined uncertainty budget from influencing factors.

    Accepts factor inputs and calibration parameters, returns the combined
    uncertainty budget with individual factor contributions and sensitivity table.

    Requirements: R3
    """
    # Convert Pydantic schemas to service data classes
    factor_inputs: list[FactorInput] = []
    for f in request.factors:
        factor_inputs.append(
            FactorInput(
                factor=InfluencingFactor(f.factor),
                value=f.value,
                unit=f.unit,
                additional_params=f.additional_params,
            )
        )

    calibration_params = UncertaintyCalibrationParams(
        model=UncertaintyCurveModel(request.calibration_params.model),
        coefficients=request.calibration_params.coefficients,
    )

    # Compute combined uncertainty
    budget = compute_combined_uncertainty(
        factor_inputs=factor_inputs,
        analyte=request.analyte,
        calibration_params=calibration_params,
    )

    # Generate sensitivity table
    sensitivity_table = generate_sensitivity_table(budget)

    # Serialize response
    return {
        "analyte": request.analyte,
        "species": request.species,
        "combined_uncertainty_percent": budget.combined_uncertainty_percent,
        "factors": [
            {
                "factor": fc.factor.value,
                "uncertainty_percent": fc.uncertainty_percent,
                "rank": fc.rank,
                "most_affected_range": list(fc.most_affected_range),
                "status": fc.status,
            }
            for fc in budget.factors
        ],
        "excluded_factors": [f.value for f in budget.excluded_factors],
        "warnings": budget.warnings,
        "sensitivity_table": sensitivity_table,
    }


# =============================================================================
# Comparison Endpoints
# =============================================================================


@app.post("/api/comparison/compare")
def compare_models(
    request: ComparisonRequest,
    db: Session = Depends(get_db),
):
    """Compare analyzer specifications side-by-side.

    Accepts 2-10 model IDs and returns a comparison table with shared analytes,
    TAE exceedance warnings, and footnotes.

    Requirements: R5.5
    """
    try:
        result = compare_analyzers(
            session=db,
            model_ids=request.model_ids,
            species=request.species,
            analytes=request.analytes,
            include_baseline=request.include_baseline,
            baseline_spec=request.baseline_spec,
        )
    except ComparisonError as e:
        raise HTTPException(status_code=400, detail=e.message)

    # Handle NoSharedAnalytesResult
    if isinstance(result, NoSharedAnalytesResult):
        return {
            "status": "no_shared_analytes",
            "message": result.message,
            "analytes_per_model": result.analytes_per_model,
        }

    # Serialize ComparisonTable
    return {
        "status": "success",
        "columns": result.columns,
        "rows": {
            analyte: {
                model_name: {
                    "analyte": row.analyte,
                    "species": row.species,
                    "curve_model": row.curve_model,
                    "minimum_slope": row.minimum_slope,
                    "lod": row.lod,
                    "loq": row.loq,
                    "reportable_range": list(row.reportable_range) if row.reportable_range else None,
                    "tae_percent": row.tae_percent,
                    "cv_percent": row.cv_percent,
                    "data_source": row.data_source,
                    "uncertainty_notes": row.uncertainty_notes,
                }
                for model_name, row in model_rows.items()
            }
            for analyte, model_rows in result.rows.items()
        },
        "footnotes": result.footnotes,
        "warnings": [
            {
                "analyte": w.analyte,
                "baseline_tae": w.baseline_tae,
                "reference_tae": w.reference_tae,
                "difference": w.difference,
                "top_influencing_factors": w.top_influencing_factors,
            }
            for w in result.warnings
        ],
    }


# =============================================================================
# Export Endpoints
# =============================================================================


@app.post("/api/export/{format}")
def export_comparison(
    format: ExportFormatEnum,
    request: ExportRequest,
    db: Session = Depends(get_db),
):
    """Export comparison table as CSV or PDF file.

    Generates the comparison table for given model_ids, then exports it
    in the requested format with optional citations, uncertainty notes,
    and computation parameters.

    Requirements: R7.4
    """
    # First, generate the comparison table
    try:
        result = compare_analyzers(
            session=db,
            model_ids=request.model_ids,
            species=request.species,
            analytes=request.analytes,
            include_baseline=request.include_baseline,
            baseline_spec=request.baseline_spec,
        )
    except ComparisonError as e:
        raise HTTPException(status_code=400, detail=e.message)

    # Handle NoSharedAnalytesResult - cannot export empty table
    if isinstance(result, NoSharedAnalytesResult):
        raise HTTPException(
            status_code=404,
            detail="No shared analytes found among selected models. Nothing to export.",
        )

    # Build export options
    export_options = ExportOptions(
        format=format.value,
        include_citations=request.include_citations,
        include_uncertainty_notes=request.include_uncertainty_notes,
        include_computation_params=request.include_computation_params,
    )

    # Export the table
    export_result = export_table(
        table=result,
        options=export_options,
        computation_params=request.computation_params,
    )

    # Handle export errors
    if isinstance(export_result, dict):
        if "error" in export_result:
            raise HTTPException(status_code=500, detail=export_result["reason"])
        if "message" in export_result:
            raise HTTPException(status_code=404, detail=export_result["message"])

    # Return streaming file response
    if format == ExportFormatEnum.csv:
        return StreamingResponse(
            io.BytesIO(export_result),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=comparison_export.csv"},
        )
    else:  # pdf
        return StreamingResponse(
            io.BytesIO(export_result),
            media_type="application/pdf",
            headers={"Content-Disposition": "attachment; filename=comparison_export.pdf"},
        )


# Include catalog router in the app (must be after all @router endpoints are defined)
app.include_router(router)
