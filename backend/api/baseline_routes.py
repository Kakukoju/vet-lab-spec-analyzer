"""FastAPI routes for baseline computation and curve fitting.

Provides endpoints for baseline specification computation, curve fitting,
and model recommendation.

Requirements covered: R1, R2
"""

from enum import Enum

import numpy as np
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator

from backend.services.baseline_calculator import (
    CalibrationParams,
    CurveModel,
    InsufficientDataError,
    OpticalResolutionError,
    compute_baseline,
    fit_all_models,
    recommend_model,
)


# =============================================================================
# Enums for Validation
# =============================================================================


class SpeciesEnum(str, Enum):
    """Supported species for baseline computation."""

    DOG = "Dog"
    CAT = "Cat"
    HORSE = "Horse"
    AVIAN = "Avian"


class CurveModelEnum(str, Enum):
    """Supported calibration curve model types."""

    LINEAR = "linear"
    QUADRATIC = "quadratic"
    LOGARITHMIC = "logarithmic"


# =============================================================================
# Request Models
# =============================================================================


class BaselineRequest(BaseModel):
    """Request body for POST /api/baseline/compute.

    Validates optical_resolution is within 0.001-0.1 range, species is one
    of the supported enums, and analyte is a non-empty string.
    """

    optical_resolution: float = Field(
        ..., ge=0.001, le=0.1, description="Optical resolution in OD units (0.001 to 0.1)"
    )
    analyte: str = Field(..., min_length=1, description="Analyte name (e.g., ALB, BUN)")
    species: SpeciesEnum = Field(..., description="Species (Dog, Cat, Horse, Avian)")
    calibration_slope: float = Field(..., description="Calibration curve slope coefficient")
    calibration_intercept: float = Field(
        ..., description="Calibration curve intercept coefficient"
    )
    calibration_quadratic_coefficient: float | None = Field(
        default=None, description="Quadratic coefficient used when curve_model is quadratic"
    )
    curve_model: CurveModelEnum = Field(
        default=CurveModelEnum.LINEAR, description="Calibration curve model type"
    )
    clinical_range_low: float = Field(
        ..., gt=0, description="Lower bound of clinically relevant concentration range"
    )
    clinical_range_high: float = Field(
        ..., gt=0, description="Upper bound of clinically relevant concentration range"
    )

    @field_validator("clinical_range_high")
    @classmethod
    def clinical_range_high_must_exceed_low(cls, v: float, info) -> float:
        """Ensure clinical_range_high > clinical_range_low."""
        if "clinical_range_low" in info.data and v <= info.data["clinical_range_low"]:
            raise ValueError("clinical_range_high must be greater than clinical_range_low")
        return v


class CurveFitRequest(BaseModel):
    """Request body for POST /api/curve-fit.

    Requires at least 4 concentration and OD value data points.
    """

    analyte: str = Field(..., min_length=1, description="Analyte name")
    species: str = Field(..., min_length=1, description="Species name")
    concentrations: list[float] = Field(
        ..., min_length=4, description="Concentration values (minimum 4 points)"
    )
    od_values: list[float] = Field(
        ..., min_length=4, description="Corresponding OD values (minimum 4 points)"
    )

    @field_validator("od_values")
    @classmethod
    def arrays_must_match_length(cls, v: list[float], info) -> list[float]:
        """Ensure concentrations and od_values have the same length."""
        if "concentrations" in info.data and len(v) != len(info.data["concentrations"]):
            raise ValueError(
                "od_values must have the same length as concentrations"
            )
        return v


class CurveFitRecommendRequest(BaseModel):
    """Request body for POST /api/curve-fit/recommend.

    Same data as CurveFitRequest; returns the single best recommended model.
    """

    analyte: str = Field(..., min_length=1, description="Analyte name")
    species: str = Field(..., min_length=1, description="Species name")
    concentrations: list[float] = Field(
        ..., min_length=4, description="Concentration values (minimum 4 points)"
    )
    od_values: list[float] = Field(
        ..., min_length=4, description="Corresponding OD values (minimum 4 points)"
    )

    @field_validator("od_values")
    @classmethod
    def arrays_must_match_length(cls, v: list[float], info) -> list[float]:
        """Ensure concentrations and od_values have the same length."""
        if "concentrations" in info.data and len(v) != len(info.data["concentrations"]):
            raise ValueError(
                "od_values must have the same length as concentrations"
            )
        return v


# =============================================================================
# Response Models
# =============================================================================


class BaselineSpecResponse(BaseModel):
    """Response body for baseline computation."""

    analyte: str
    species: str
    minimum_slope: float
    lod: float
    max_concentration: float
    reportable_range: tuple[float, float]
    min_tae_percent: float
    optical_resolution: float
    curve_model: str
    flag_low_slope: bool


class CurveFitResultResponse(BaseModel):
    """Response body for a single curve fit result."""

    model: str
    coefficients: list[float]
    r_squared: float
    residuals: list[float]


class CurveFitRecommendResponse(BaseModel):
    """Response body for model recommendation."""

    recommended: CurveFitResultResponse | None = None
    all_results: list[CurveFitResultResponse]
    message: str


# =============================================================================
# Router
# =============================================================================

router = APIRouter(tags=["baseline"])


# =============================================================================
# Endpoints
# =============================================================================


@router.post("/api/baseline/compute", response_model=BaselineSpecResponse)
def compute_baseline_endpoint(request: BaselineRequest) -> BaselineSpecResponse:
    """Compute baseline specification for a given analyte/species.

    Validates input parameters and delegates to BaselineCalculator service.
    Returns computed BaselineSpec including LoD, max concentration,
    reportable range, minimum TAE, and low-slope flag.
    """
    # Build CalibrationParams from request
    curve_model = CurveModel(request.curve_model.value)

    if curve_model == CurveModel.QUADRATIC:
        coefficients = [
            request.calibration_quadratic_coefficient or 0.0,
            request.calibration_slope,
            request.calibration_intercept,
        ]
    else:
        coefficients = [request.calibration_slope, request.calibration_intercept]

    calibration_params = CalibrationParams(
        model=curve_model,
        coefficients=coefficients,
    )

    clinical_range = (request.clinical_range_low, request.clinical_range_high)

    try:
        result = compute_baseline(
            optical_resolution=request.optical_resolution,
            calibration_params=calibration_params,
            species=request.species.value,
            analyte=request.analyte,
            clinical_range=clinical_range,
        )
    except OpticalResolutionError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    return BaselineSpecResponse(
        analyte=result.analyte,
        species=result.species,
        minimum_slope=result.minimum_slope,
        lod=result.lod,
        max_concentration=result.max_concentration,
        reportable_range=result.reportable_range,
        min_tae_percent=result.min_tae_percent,
        optical_resolution=result.optical_resolution,
        curve_model=result.curve_model.value,
        flag_low_slope=result.flag_low_slope,
    )


@router.post("/api/curve-fit", response_model=list[CurveFitResultResponse])
def curve_fit_endpoint(request: CurveFitRequest) -> list[CurveFitResultResponse]:
    """Fit all supported curve models to provided concentration-OD data.

    Returns fit results for all models that can be successfully fitted,
    including coefficients, R² values, and residuals.
    """
    concentrations = np.array(request.concentrations)
    od_values = np.array(request.od_values)

    try:
        results = fit_all_models(concentrations, od_values)
    except InsufficientDataError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    return [
        CurveFitResultResponse(
            model=r.model.value,
            coefficients=r.coefficients,
            r_squared=r.r_squared,
            residuals=r.residuals.tolist(),
        )
        for r in results
    ]


@router.post("/api/curve-fit/recommend", response_model=CurveFitRecommendResponse)
def curve_fit_recommend_endpoint(
    request: CurveFitRecommendRequest,
) -> CurveFitRecommendResponse:
    """Recommend the best curve model for the provided data.

    Fits all models, then selects the best one based on R² threshold (0.995)
    and parameter preference order (Linear > Logarithmic > Quadratic).
    """
    concentrations = np.array(request.concentrations)
    od_values = np.array(request.od_values)

    try:
        all_results = fit_all_models(concentrations, od_values)
    except InsufficientDataError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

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

    if recommended:
        recommended_response = CurveFitResultResponse(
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
        recommended_response = None
        message = (
            "No model achieved R² >= 0.995. "
            "Consider using a piecewise model with multiple segments."
        )

    return CurveFitRecommendResponse(
        recommended=recommended_response,
        all_results=all_responses,
        message=message,
    )
