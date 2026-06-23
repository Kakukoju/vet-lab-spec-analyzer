"""Spec_Catalog service for managing analyzer specs, literature entries, and species references."""

from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy.orm import Session

from backend.config import (
    LITERATURE_OVERLAP_THRESHOLD,
    MIN_LITERATURE_SAMPLE_SIZE,
    SPECIES_DIVERGENCE_FACTOR,
    SUPPORTED_SPECIES,
)
from backend.models.analyzer_spec import AnalyzerCategory, AnalyzerSpec
from backend.models.analyte_spec import AnalyteSpec, DataSource, Species
from backend.models.database import get_session
from backend.models.literature_entry import LiteratureEntry
from backend.models.species_reference import SpeciesReference


# Supported manufacturers (R5.4)
SUPPORTED_MANUFACTURERS = [
    "IDEXX",
    "Heska",
    "Abaxis/Zoetis",
    "Sysmex",
    "Horiba",
]

# Valid categories for analyzer specs
VALID_CATEGORIES = [c.value for c in AnalyzerCategory]

# Valid species values
VALID_SPECIES_VALUES = [s.value for s in Species]

# Valid data source values
VALID_DATA_SOURCES = [ds.value for ds in DataSource]


# =============================================================================
# Data Classes for Results
# =============================================================================


@dataclass
class SpeciesReferenceResult:
    """Result for a successful species reference lookup."""

    available: bool = True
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


@dataclass
class UnavailableReference:
    """Result indicating reference data is unavailable."""

    available: bool = False
    message: str = ""


# =============================================================================
# Exceptions
# =============================================================================


class ValidationError(Exception):
    """Raised when input data fails validation."""

    def __init__(self, missing_fields: list[str] | None = None, message: str | None = None):
        self.missing_fields = missing_fields or []
        self.message = message or f"Missing mandatory fields: {', '.join(self.missing_fields)}"
        super().__init__(self.message)


class DuplicateEntryError(Exception):
    """Raised when a duplicate literature entry is detected."""

    def __init__(self, analyte: str, species: str, citation: str):
        self.message = (
            f"A matching record already exists for analyte='{analyte}', "
            f"species='{species}', citation='{citation}'"
        )
        super().__init__(self.message)


# =============================================================================
# Species Reference Functions (Task 2.1)
# =============================================================================


def get_species_reference(
    session: Session, species: str, analyte: str
) -> SpeciesReferenceResult | UnavailableReference:
    """Get species-specific reference interval and clinical range for an analyte.

    Args:
        session: SQLAlchemy database session.
        species: Species name (Dog, Cat, Horse, Avian).
        analyte: Analyte name (e.g., ALB, BUN).

    Returns:
        SpeciesReferenceResult if data exists, UnavailableReference otherwise.
    """
    # Validate species
    if species not in SUPPORTED_SPECIES:
        return UnavailableReference(
            message=f"Unsupported species: '{species}'. Must be one of: {SUPPORTED_SPECIES}"
        )

    # Parse species enum
    try:
        species_enum = Species(species)
    except ValueError:
        return UnavailableReference(
            message=f"Unsupported species: '{species}'. Must be one of: {SUPPORTED_SPECIES}"
        )

    # Query the database
    ref = (
        session.query(SpeciesReference)
        .filter(
            SpeciesReference.species == species_enum,
            SpeciesReference.analyte_name == analyte,
        )
        .first()
    )

    if ref is None:
        return UnavailableReference(
            message=(
                f"Analyte '{analyte}' is unavailable for baseline computation "
                f"for species '{species}'. Data is excluded from computed results."
            )
        )

    return SpeciesReferenceResult(
        available=True,
        analyte_name=ref.analyte_name,
        species=species,
        reference_interval_low=ref.reference_interval_low,
        reference_interval_high=ref.reference_interval_high,
        cutoff_value=ref.cutoff_value,
        clinical_range_low=ref.clinical_range_low,
        clinical_range_high=ref.clinical_range_high,
        unit=ref.unit,
        requires_species_specific_cal=ref.requires_species_specific_cal,
        clinical_tea_goal=ref.clinical_tea_goal,
        tea_source=ref.tea_source,
        optimal_wavelength_nm=ref.optimal_wavelength_nm,
    )


def list_analytes_by_species(
    session: Session, species: str
) -> list[SpeciesReferenceResult] | UnavailableReference:
    """List all available analytes for a given species.

    Args:
        session: SQLAlchemy database session.
        species: Species name (Dog, Cat, Horse, Avian).

    Returns:
        List of SpeciesReferenceResult sorted by analyte name, or UnavailableReference.
    """
    # Validate species
    if species not in SUPPORTED_SPECIES:
        return UnavailableReference(
            message=f"Unsupported species: '{species}'. Must be one of: {SUPPORTED_SPECIES}"
        )

    try:
        species_enum = Species(species)
    except ValueError:
        return UnavailableReference(
            message=f"Unsupported species: '{species}'. Must be one of: {SUPPORTED_SPECIES}"
        )

    refs = (
        session.query(SpeciesReference)
        .filter(SpeciesReference.species == species_enum)
        .order_by(SpeciesReference.analyte_name)
        .all()
    )

    if not refs:
        return UnavailableReference(
            message=f"No analyte data available for species '{species}'."
        )

    results = []
    for ref in refs:
        results.append(SpeciesReferenceResult(
            available=True,
            analyte_name=ref.analyte_name,
            species=species,
            reference_interval_low=ref.reference_interval_low,
            reference_interval_high=ref.reference_interval_high,
            cutoff_value=ref.cutoff_value,
            clinical_range_low=ref.clinical_range_low,
            clinical_range_high=ref.clinical_range_high,
            unit=ref.unit,
            requires_species_specific_cal=ref.requires_species_specific_cal,
            clinical_tea_goal=ref.clinical_tea_goal,
            tea_source=ref.tea_source,
            optimal_wavelength_nm=ref.optimal_wavelength_nm,
        ))

    return results


def compute_species_specific_calibration_flag(
    session: Session, species: str, analyte: str
) -> bool:
    """Determine if a species-analyte combo requires species-specific calibration.

    Flagged when the species' clinical_range upper bound differs by a factor of
    SPECIES_DIVERGENCE_FACTOR (3.0) or more from the highest upper bound among
    the other supported species.

    Args:
        session: SQLAlchemy database session.
        species: Species name.
        analyte: Analyte name.

    Returns:
        True if species-specific calibration is required, False otherwise.
    """
    if species not in SUPPORTED_SPECIES:
        return False

    try:
        species_enum = Species(species)
    except ValueError:
        return False

    # Get the target species' reference
    target_ref = (
        session.query(SpeciesReference)
        .filter(
            SpeciesReference.species == species_enum,
            SpeciesReference.analyte_name == analyte,
        )
        .first()
    )

    if target_ref is None:
        return False

    # Get all other species' references for the same analyte
    other_refs = (
        session.query(SpeciesReference)
        .filter(
            SpeciesReference.analyte_name == analyte,
            SpeciesReference.species != species_enum,
        )
        .all()
    )

    if not other_refs:
        return False

    target_upper = target_ref.clinical_range_high
    max_other_upper = max(r.clinical_range_high for r in other_refs)

    # Check if target differs by factor >= 3.0 from the highest other
    if max_other_upper <= 0 or target_upper <= 0:
        return False

    ratio = target_upper / max_other_upper
    inverse_ratio = max_other_upper / target_upper

    return ratio >= SPECIES_DIVERGENCE_FACTOR or inverse_ratio >= SPECIES_DIVERGENCE_FACTOR


def update_calibration_flags(
    session: Session, analyte: str | None = None
) -> int:
    """Update requires_species_specific_cal flags for all species-analyte combos.

    Args:
        session: SQLAlchemy database session.
        analyte: Optional analyte name to limit updates. If None, updates all.

    Returns:
        Number of records updated.
    """
    query = session.query(SpeciesReference)
    if analyte is not None:
        query = query.filter(SpeciesReference.analyte_name == analyte)

    refs = query.all()
    updated_count = 0

    for ref in refs:
        new_flag = compute_species_specific_calibration_flag(
            session, ref.species.value, ref.analyte_name
        )
        if ref.requires_species_specific_cal != new_flag:
            ref.requires_species_specific_cal = new_flag
            updated_count += 1

    session.commit()
    return updated_count


# =============================================================================
# Analyzer Specification Functions (Task 2.2)
# =============================================================================


def _validate_analyzer_spec_data(data: dict[str, Any]) -> list[str]:
    """Validate analyzer specification data and return list of error messages.

    Checks:
    - manufacturer: required, max 100 chars
    - model_name: required, max 100 chars
    - category: required, must be one of biochemistry/immunology/hematology
    - wavelength_nm: required, must be positive numeric
    - resolution_od: required, must be positive numeric
    - path_length_mm: required, must be positive numeric
    - publication_date: required
    - analyte_specs: must include at least one analyte with tae_percent, lod,
      reportable_range_low, and reportable_range_high
    """
    errors: list[str] = []

    # Required top-level fields
    required_fields = [
        "manufacturer",
        "model_name",
        "category",
        "wavelength_nm",
        "resolution_od",
        "path_length_mm",
        "publication_date",
    ]

    missing_fields = [f for f in required_fields if f not in data or data[f] is None]
    if missing_fields:
        errors.append(f"Missing required fields: {', '.join(missing_fields)}")

    # Manufacturer validation
    if "manufacturer" in data and data["manufacturer"] is not None:
        if not isinstance(data["manufacturer"], str) or len(data["manufacturer"].strip()) == 0:
            errors.append("manufacturer must be a non-empty string")
        elif len(data["manufacturer"]) > 100:
            errors.append("manufacturer must not exceed 100 characters")

    # Model name validation
    if "model_name" in data and data["model_name"] is not None:
        if not isinstance(data["model_name"], str) or len(data["model_name"].strip()) == 0:
            errors.append("model_name must be a non-empty string")
        elif len(data["model_name"]) > 100:
            errors.append("model_name must not exceed 100 characters")

    # Category validation
    if "category" in data and data["category"] is not None:
        if data["category"] not in VALID_CATEGORIES:
            errors.append(
                f"category must be one of: {', '.join(VALID_CATEGORIES)}"
            )

    # Numeric field validation
    numeric_fields = ["wavelength_nm", "resolution_od", "path_length_mm"]
    for field in numeric_fields:
        if field in data and data[field] is not None:
            if not isinstance(data[field], (int, float)):
                errors.append(f"{field} must be a numeric value")
            elif data[field] <= 0:
                errors.append(f"{field} must be a positive value")

    # Publication date validation
    if "publication_date" in data and data["publication_date"] is not None:
        if not isinstance(data["publication_date"], (date, str)):
            errors.append("publication_date must be a valid date")

    # Analyte specs validation (R5.2)
    analyte_specs = data.get("analyte_specs", [])
    if not analyte_specs or len(analyte_specs) == 0:
        errors.append(
            "Must include at least one analyte specification with tae_percent, lod, "
            "and reportable_range_low/reportable_range_high"
        )
    else:
        valid_analyte_found = False
        for i, analyte in enumerate(analyte_specs):
            analyte_missing: list[str] = []

            # Check required analyte fields
            if "analyte_name" not in analyte or not analyte.get("analyte_name"):
                analyte_missing.append("analyte_name")
            if "species" not in analyte or not analyte.get("species"):
                analyte_missing.append("species")
            elif analyte.get("species") not in VALID_SPECIES_VALUES:
                errors.append(
                    f"analyte_specs[{i}].species must be one of: {', '.join(VALID_SPECIES_VALUES)}"
                )
            if "data_source" not in analyte or not analyte.get("data_source"):
                analyte_missing.append("data_source")
            elif analyte.get("data_source") not in VALID_DATA_SOURCES:
                errors.append(
                    f"analyte_specs[{i}].data_source must be one of: {', '.join(VALID_DATA_SOURCES)}"
                )

            # Check TAE, LoD, Reportable_Range (required per R5.2)
            has_tae = "tae_percent" in analyte and analyte["tae_percent"] is not None
            has_lod = "lod" in analyte and analyte["lod"] is not None
            has_range_low = "reportable_range_low" in analyte and analyte["reportable_range_low"] is not None
            has_range_high = "reportable_range_high" in analyte and analyte["reportable_range_high"] is not None

            missing_analyte_required: list[str] = []
            if not has_tae:
                missing_analyte_required.append("tae_percent")
            if not has_lod:
                missing_analyte_required.append("lod")
            if not has_range_low:
                missing_analyte_required.append("reportable_range_low")
            if not has_range_high:
                missing_analyte_required.append("reportable_range_high")

            if missing_analyte_required:
                analyte_missing.extend(missing_analyte_required)

            if analyte_missing:
                errors.append(
                    f"analyte_specs[{i}] missing required fields: {', '.join(analyte_missing)}"
                )

            # An analyte is valid if it has all required core fields
            if has_tae and has_lod and has_range_low and has_range_high:
                valid_analyte_found = True

        if not valid_analyte_found and not any("Must include at least one" in e for e in errors):
            errors.append(
                "Must include at least one analyte with tae_percent, lod, "
                "and reportable_range_low/reportable_range_high"
            )

    return errors


def add_analyzer_spec(data: dict[str, Any], session: Session | None = None) -> AnalyzerSpec:
    """Add a new analyzer specification to the catalog.

    Validates the input data and persists the analyzer spec along with
    its associated analyte specs.

    Args:
        data: Dictionary containing analyzer spec fields and nested analyte_specs.
        session: Optional SQLAlchemy session. If None, creates a new one.

    Returns:
        The created AnalyzerSpec ORM instance.

    Raises:
        ValidationError: If required fields are missing or invalid.
    """
    errors = _validate_analyzer_spec_data(data)
    if errors:
        raise ValidationError(message="; ".join(errors))

    # Parse publication_date if it's a string
    pub_date = data["publication_date"]
    if isinstance(pub_date, str):
        pub_date = date.fromisoformat(pub_date)

    # Create the AnalyzerSpec instance
    analyzer_spec = AnalyzerSpec(
        manufacturer=data["manufacturer"].strip(),
        model_name=data["model_name"].strip(),
        category=AnalyzerCategory(data["category"]),
        wavelength_nm=float(data["wavelength_nm"]),
        resolution_od=float(data["resolution_od"]),
        path_length_mm=float(data["path_length_mm"]),
        publication_date=pub_date,
    )

    # Create associated AnalyteSpec instances
    analyte_specs_data = data.get("analyte_specs", [])
    for analyte_data in analyte_specs_data:
        analyte_spec = AnalyteSpec(
            analyte_name=analyte_data["analyte_name"],
            species=Species(analyte_data["species"]),
            tae_percent=float(analyte_data["tae_percent"]),
            lod=float(analyte_data["lod"]),
            loq=float(analyte_data["loq"]) if analyte_data.get("loq") is not None else None,
            reportable_range_low=float(analyte_data["reportable_range_low"]),
            reportable_range_high=float(analyte_data["reportable_range_high"]),
            cv_percent=float(analyte_data["cv_percent"]) if analyte_data.get("cv_percent") is not None else None,
            data_source=DataSource(analyte_data["data_source"]),
            uncertainty_note=analyte_data.get("uncertainty_note"),
        )
        analyzer_spec.analyte_specs.append(analyte_spec)

    # Persist to database
    own_session = session is None
    if own_session:
        session_gen = get_session()
        session = next(session_gen)

    try:
        session.add(analyzer_spec)
        session.commit()
        session.refresh(analyzer_spec)
        return analyzer_spec
    except Exception:
        session.rollback()
        raise
    finally:
        if own_session:
            session.close()


def get_analyzer_specs(session: Session | None = None) -> list[AnalyzerSpec]:
    """Retrieve all stored analyzer specifications.

    Args:
        session: Optional SQLAlchemy session. If None, creates a new one.

    Returns:
        List of all AnalyzerSpec records with their associated analyte specs.
    """
    own_session = session is None
    if own_session:
        session_gen = get_session()
        session = next(session_gen)

    try:
        specs = session.query(AnalyzerSpec).all()
        # Eagerly load analyte_specs to avoid lazy loading issues after session close
        for spec in specs:
            _ = spec.analyte_specs
        return specs
    finally:
        if own_session:
            session.close()


def get_supported_manufacturers() -> list[str]:
    """Return the list of supported manufacturers (R5.4).

    Returns:
        Copy of the supported manufacturer names list.
    """
    return SUPPORTED_MANUFACTURERS.copy()


# =============================================================================
# Literature Entry Functions (Task 2.3)
# =============================================================================


def _compute_overlap_ratio(
    lit_low: float | None,
    lit_high: float | None,
    mfr_low: float,
    mfr_high: float,
) -> float:
    """Compute overlap ratio between literature range and manufacturer range.

    Overlap = intersection length / union length.
    Returns a value between 0.0 and 1.0.
    """
    # If literature entry only has one bound, treat it as a point (low == high)
    effective_lit_low = lit_low if lit_low is not None else lit_high
    effective_lit_high = lit_high if lit_high is not None else lit_low

    if effective_lit_low is None or effective_lit_high is None:
        # Should not happen after validation, but guard anyway
        return 1.0

    # Ensure ordering
    if effective_lit_low > effective_lit_high:
        effective_lit_low, effective_lit_high = effective_lit_high, effective_lit_low

    # Compute intersection
    intersection_low = max(effective_lit_low, mfr_low)
    intersection_high = min(effective_lit_high, mfr_high)
    intersection_length = max(0.0, intersection_high - intersection_low)

    # Compute union
    union_low = min(effective_lit_low, mfr_low)
    union_high = max(effective_lit_high, mfr_high)
    union_length = union_high - union_low

    if union_length <= 0:
        return 1.0  # Both ranges are points at the same value

    return intersection_length / union_length


def _build_uncertainty_note(
    lit_low: float | None,
    lit_high: float | None,
    mfr_low: float,
    mfr_high: float,
    overlap_ratio: float,
) -> str:
    """Build an Uncertainty_Note describing the discrepancy between literature and manufacturer ranges."""
    lit_range_str = f"[{lit_low}, {lit_high}]"
    mfr_range_str = f"[{mfr_low}, {mfr_high}]"
    overlap_pct = overlap_ratio * 100

    return (
        f"Literature range {lit_range_str} overlaps {overlap_pct:.1f}% with "
        f"manufacturer range {mfr_range_str}. "
        f"Overlap is below the 50% threshold, indicating significant divergence "
        f"between literature-sourced and manufacturer-sourced data."
    )


def _validate_literature_entry_fields(data: dict) -> list[str]:
    """Validate mandatory fields for a literature entry. Returns list of missing field names."""
    missing = []

    # Basic mandatory fields
    mandatory_simple = ["analyte_name", "species", "unit", "authors", "title", "journal", "year"]
    for field in mandatory_simple:
        if field not in data or data[field] is None or (isinstance(data[field], str) and not data[field].strip()):
            missing.append(field)

    # At least one of measured_value_low or measured_value_high must be present
    has_low = data.get("measured_value_low") is not None
    has_high = data.get("measured_value_high") is not None
    if not has_low and not has_high:
        missing.append("measured_value_low or measured_value_high")

    # At least one of doi or pages must be present
    has_doi = data.get("doi") is not None and (not isinstance(data.get("doi"), str) or data["doi"].strip())
    has_pages = data.get("pages") is not None and (not isinstance(data.get("pages"), str) or data["pages"].strip())
    if not has_doi and not has_pages:
        missing.append("doi or pages")

    # sample_size is mandatory
    sample_size = data.get("sample_size")
    if sample_size is None:
        missing.append("sample_size")

    return missing


def _validate_sample_size(data: dict) -> str | None:
    """Validate sample_size >= MIN_LITERATURE_SAMPLE_SIZE. Returns error message or None."""
    sample_size = data.get("sample_size")
    if sample_size is not None and sample_size < MIN_LITERATURE_SAMPLE_SIZE:
        return f"sample_size must be at least {MIN_LITERATURE_SAMPLE_SIZE}, got {sample_size}"
    return None


def _check_duplicate(
    session: Session, analyte_name: str, species: Species, authors: str, year: int, title: str
) -> bool:
    """Check if a literature entry with the same analyte, species, and citation already exists.

    Citation is identified by authors + year + title combination.
    """
    existing = (
        session.query(LiteratureEntry)
        .filter(
            LiteratureEntry.analyte_name == analyte_name,
            LiteratureEntry.species == species,
            LiteratureEntry.authors == authors,
            LiteratureEntry.year == year,
            LiteratureEntry.title == title,
        )
        .first()
    )
    return existing is not None


def _find_manufacturer_range(
    session: Session, analyte_name: str, species: Species
) -> tuple[float, float] | None:
    """Find the manufacturer reportable range for a given analyte and species.

    Returns (reportable_range_low, reportable_range_high) or None if not found.
    """
    analyte_spec = (
        session.query(AnalyteSpec)
        .filter(
            AnalyteSpec.analyte_name == analyte_name,
            AnalyteSpec.species == species,
            AnalyteSpec.data_source == DataSource.MANUFACTURER,
        )
        .first()
    )
    if analyte_spec is None:
        return None
    return (analyte_spec.reportable_range_low, analyte_spec.reportable_range_high)


def add_literature_entry(data: dict, session: Session | None = None) -> LiteratureEntry:
    """Add a literature-sourced data entry to the Spec_Catalog.

    Validates mandatory fields, checks for duplicates, enforces sample_size >= 10,
    computes overlap with manufacturer range, and attaches Uncertainty_Note if
    overlap < 50%.

    Args:
        data: Dictionary containing literature entry fields.
        session: Optional SQLAlchemy session. If None, a new session is created.

    Returns:
        The created LiteratureEntry instance.

    Raises:
        ValidationError: If mandatory fields are missing or sample_size < 10.
        DuplicateEntryError: If a matching entry already exists.
    """
    # Step 1: Validate mandatory fields
    missing_fields = _validate_literature_entry_fields(data)
    if missing_fields:
        raise ValidationError(missing_fields=missing_fields)

    # Step 2: Validate sample_size >= 10
    sample_size_error = _validate_sample_size(data)
    if sample_size_error:
        raise ValidationError(message=sample_size_error)

    # Step 3: Parse species enum
    species_value = data["species"]
    if isinstance(species_value, Species):
        species_enum = species_value
    else:
        try:
            species_enum = Species(species_value)
        except ValueError:
            raise ValidationError(
                message=f"Invalid species value: '{species_value}'. "
                f"Must be one of: {[s.value for s in Species]}"
            )

    # Manage session lifecycle
    own_session = session is None
    if own_session:
        session_gen = get_session()
        session = next(session_gen)

    try:
        # Step 4: Check for duplicates
        if _check_duplicate(
            session,
            analyte_name=data["analyte_name"],
            species=species_enum,
            authors=data["authors"],
            year=data["year"],
            title=data["title"],
        ):
            citation_str = f"{data['authors']} ({data['year']})"
            raise DuplicateEntryError(
                analyte=data["analyte_name"],
                species=species_enum.value,
                citation=citation_str,
            )

        # Step 5: Check overlap with manufacturer range and build uncertainty note
        uncertainty_note = None
        mfr_range = _find_manufacturer_range(session, data["analyte_name"], species_enum)

        if mfr_range is not None:
            lit_low = data.get("measured_value_low")
            lit_high = data.get("measured_value_high")
            overlap_ratio = _compute_overlap_ratio(
                lit_low, lit_high, mfr_range[0], mfr_range[1]
            )

            if overlap_ratio < LITERATURE_OVERLAP_THRESHOLD:
                uncertainty_note = _build_uncertainty_note(
                    lit_low, lit_high, mfr_range[0], mfr_range[1], overlap_ratio
                )

        # Step 6: Create the LiteratureEntry (source_type always "literature")
        entry = LiteratureEntry(
            analyte_name=data["analyte_name"],
            species=species_enum,
            measured_value_low=data.get("measured_value_low"),
            measured_value_high=data.get("measured_value_high"),
            unit=data["unit"],
            authors=data["authors"],
            title=data["title"],
            journal=data["journal"],
            year=data["year"],
            volume=data.get("volume"),
            pages=data.get("pages"),
            doi=data.get("doi"),
            sample_size=data["sample_size"],
            breed_composition=data.get("breed_composition"),
            age_range_min=data.get("age_range_min", 0.0),
            age_range_max=data.get("age_range_max", 0.0),
            age_unit=data.get("age_unit", "years"),
            sex_distribution=data.get("sex_distribution"),
            source_type="literature",
        )

        session.add(entry)
        session.flush()  # Get the entry ID before commit

        # Step 7: If there's an uncertainty note, create a literature-sourced AnalyteSpec
        # record with the note attached (per R6.4: retain both values and attach note)
        if uncertainty_note is not None:
            mfr_spec = (
                session.query(AnalyteSpec)
                .filter(
                    AnalyteSpec.analyte_name == data["analyte_name"],
                    AnalyteSpec.species == species_enum,
                    AnalyteSpec.data_source == DataSource.MANUFACTURER,
                )
                .first()
            )
            if mfr_spec is not None:
                lit_analyte_spec = AnalyteSpec(
                    analyzer_id=mfr_spec.analyzer_id,
                    analyte_name=data["analyte_name"],
                    species=species_enum,
                    tae_percent=mfr_spec.tae_percent,
                    lod=mfr_spec.lod,
                    loq=mfr_spec.loq,
                    reportable_range_low=(
                        data.get("measured_value_low") or data.get("measured_value_high")
                    ),
                    reportable_range_high=(
                        data.get("measured_value_high") or data.get("measured_value_low")
                    ),
                    cv_percent=mfr_spec.cv_percent,
                    data_source=DataSource.LITERATURE,
                    uncertainty_note=uncertainty_note,
                )
                session.add(lit_analyte_spec)

        session.commit()
        session.refresh(entry)

        # Expose uncertainty_note for callers who need it
        entry._uncertainty_note = uncertainty_note  # type: ignore[attr-defined]

        return entry

    except (ValidationError, DuplicateEntryError):
        if own_session:
            session.rollback()
        raise
    except Exception:
        if own_session:
            session.rollback()
        raise
    finally:
        if own_session:
            session.close()


# =============================================================================
# Filtering and Search Functions (Task 2.4)
# =============================================================================

# Valid sortable numeric metric columns
SORTABLE_COLUMNS = [
    "tae_percent",
    "lod",
    "loq",
    "reportable_range_low",
    "reportable_range_high",
    "cv_percent",
]


@dataclass
class FilterCriteria:
    """Criteria for filtering analyte spec records."""

    manufacturer: str | None = None
    model: str | None = None
    category: str | None = None
    species: str | None = None
    analyte: str | None = None
    curve_model: str | None = None
    search_text: str | None = None  # case-insensitive substring search on analyte name
    sort_by: str | None = None  # one of SORTABLE_COLUMNS
    sort_order: str = "asc"  # "asc" or "desc"


@dataclass
class FilteredRecord:
    """A single filtered analyte spec record with joined analyzer info."""

    analyte_spec_id: int
    analyzer_id: int
    manufacturer: str
    model_name: str
    category: str
    analyte_name: str
    species: str
    tae_percent: float
    lod: float
    loq: float | None
    reportable_range_low: float
    reportable_range_high: float
    cv_percent: float | None
    data_source: str
    uncertainty_note: str | None


@dataclass
class FilterResult:
    """Result of a filter operation with records and metadata."""

    records: list[FilteredRecord]
    total_count: int
    empty_message: str | None = None  # informative message when no results found


def _build_filter_query(session: Session, criteria: FilterCriteria):
    """Build a SQLAlchemy query applying filter criteria with AND logic.

    Joins AnalyteSpec with AnalyzerSpec to access manufacturer, model, and category.
    Returns the query object before execution.
    """
    query = session.query(AnalyteSpec).join(
        AnalyzerSpec, AnalyteSpec.analyzer_id == AnalyzerSpec.id
    )

    # Apply filters with AND logic
    if criteria.manufacturer:
        query = query.filter(
            AnalyzerSpec.manufacturer.ilike(f"%{criteria.manufacturer}%")
        )

    if criteria.model:
        query = query.filter(
            AnalyzerSpec.model_name.ilike(f"%{criteria.model}%")
        )

    if criteria.category:
        # Try to match the category enum value
        try:
            cat_enum = AnalyzerCategory(criteria.category.lower())
            query = query.filter(AnalyzerSpec.category == cat_enum)
        except ValueError:
            # Invalid category - will result in empty results
            query = query.filter(AnalyzerSpec.category == None)  # noqa: E711

    if criteria.species:
        try:
            species_enum = Species(criteria.species)
            query = query.filter(AnalyteSpec.species == species_enum)
        except ValueError:
            # Invalid species - will result in empty results
            query = query.filter(AnalyteSpec.species == None)  # noqa: E711

    if criteria.analyte:
        query = query.filter(AnalyteSpec.analyte_name == criteria.analyte)

    if criteria.curve_model:
        # curve_model is stored as data_source in our schema context;
        # Since the task mentions curve_model filter but the AnalyteSpec doesn't
        # have a curve_model field, we filter by data_source as a proxy.
        # If a dedicated curve_model column is added later, update this.
        try:
            ds_enum = DataSource(criteria.curve_model.lower())
            query = query.filter(AnalyteSpec.data_source == ds_enum)
        except ValueError:
            # Invalid data source - will result in empty results
            query = query.filter(AnalyteSpec.data_source == None)  # noqa: E711

    # Case-insensitive substring search on analyte name (min 1 character)
    if criteria.search_text and len(criteria.search_text) >= 1:
        query = query.filter(
            AnalyteSpec.analyte_name.ilike(f"%{criteria.search_text}%")
        )

    return query


def _apply_sorting(query, criteria: FilterCriteria):
    """Apply sorting to the query based on criteria."""
    if criteria.sort_by and criteria.sort_by in SORTABLE_COLUMNS:
        column = getattr(AnalyteSpec, criteria.sort_by)
        if criteria.sort_order == "desc":
            query = query.order_by(column.desc().nulls_last())
        else:
            query = query.order_by(column.asc().nulls_last())
    else:
        # Default sort by analyte name
        query = query.order_by(AnalyteSpec.analyte_name)

    return query


def _build_empty_result_message(session: Session, criteria: FilterCriteria) -> str:
    """Build an informative message indicating which criteria matched zero records.

    Checks each individual criterion to identify which one(s) caused zero results.
    """
    zero_match_criteria: list[str] = []

    if criteria.manufacturer:
        count = (
            session.query(AnalyteSpec)
            .join(AnalyzerSpec, AnalyteSpec.analyzer_id == AnalyzerSpec.id)
            .filter(AnalyzerSpec.manufacturer.ilike(f"%{criteria.manufacturer}%"))
            .count()
        )
        if count == 0:
            zero_match_criteria.append(f"manufacturer='{criteria.manufacturer}'")

    if criteria.model:
        count = (
            session.query(AnalyteSpec)
            .join(AnalyzerSpec, AnalyteSpec.analyzer_id == AnalyzerSpec.id)
            .filter(AnalyzerSpec.model_name.ilike(f"%{criteria.model}%"))
            .count()
        )
        if count == 0:
            zero_match_criteria.append(f"model='{criteria.model}'")

    if criteria.category:
        try:
            cat_enum = AnalyzerCategory(criteria.category.lower())
            count = (
                session.query(AnalyteSpec)
                .join(AnalyzerSpec, AnalyteSpec.analyzer_id == AnalyzerSpec.id)
                .filter(AnalyzerSpec.category == cat_enum)
                .count()
            )
            if count == 0:
                zero_match_criteria.append(f"category='{criteria.category}'")
        except ValueError:
            zero_match_criteria.append(f"category='{criteria.category}' (invalid value)")

    if criteria.species:
        try:
            species_enum = Species(criteria.species)
            count = (
                session.query(AnalyteSpec)
                .filter(AnalyteSpec.species == species_enum)
                .count()
            )
            if count == 0:
                zero_match_criteria.append(f"species='{criteria.species}'")
        except ValueError:
            zero_match_criteria.append(f"species='{criteria.species}' (invalid value)")

    if criteria.analyte:
        count = (
            session.query(AnalyteSpec)
            .filter(AnalyteSpec.analyte_name == criteria.analyte)
            .count()
        )
        if count == 0:
            zero_match_criteria.append(f"analyte='{criteria.analyte}'")

    if criteria.search_text and len(criteria.search_text) >= 1:
        count = (
            session.query(AnalyteSpec)
            .filter(AnalyteSpec.analyte_name.ilike(f"%{criteria.search_text}%"))
            .count()
        )
        if count == 0:
            zero_match_criteria.append(f"search_text='{criteria.search_text}'")

    if zero_match_criteria:
        return (
            f"No matching records found. The following criteria matched zero records: "
            f"{', '.join(zero_match_criteria)}"
        )

    # All individual criteria match something, but combination yields nothing
    active_criteria = []
    if criteria.manufacturer:
        active_criteria.append(f"manufacturer='{criteria.manufacturer}'")
    if criteria.model:
        active_criteria.append(f"model='{criteria.model}'")
    if criteria.category:
        active_criteria.append(f"category='{criteria.category}'")
    if criteria.species:
        active_criteria.append(f"species='{criteria.species}'")
    if criteria.analyte:
        active_criteria.append(f"analyte='{criteria.analyte}'")
    if criteria.search_text:
        active_criteria.append(f"search_text='{criteria.search_text}'")
    if criteria.curve_model:
        active_criteria.append(f"curve_model='{criteria.curve_model}'")

    return (
        f"No matching records found. The combination of all applied criteria "
        f"({', '.join(active_criteria)}) returned zero results, "
        f"though individual criteria may have matches."
    )


def _analyte_spec_to_filtered_record(analyte_spec: AnalyteSpec) -> FilteredRecord:
    """Convert an AnalyteSpec ORM instance to a FilteredRecord dataclass."""
    analyzer = analyte_spec.analyzer
    return FilteredRecord(
        analyte_spec_id=analyte_spec.id,
        analyzer_id=analyte_spec.analyzer_id,
        manufacturer=analyzer.manufacturer,
        model_name=analyzer.model_name,
        category=analyzer.category.value,
        analyte_name=analyte_spec.analyte_name,
        species=analyte_spec.species.value,
        tae_percent=analyte_spec.tae_percent,
        lod=analyte_spec.lod,
        loq=analyte_spec.loq,
        reportable_range_low=analyte_spec.reportable_range_low,
        reportable_range_high=analyte_spec.reportable_range_high,
        cv_percent=analyte_spec.cv_percent,
        data_source=analyte_spec.data_source.value,
        uncertainty_note=analyte_spec.uncertainty_note,
    )


def filter_records(
    criteria: FilterCriteria, session: Session | None = None
) -> FilterResult:
    """Filter analyte spec records using AND logic across all specified criteria.

    Supports filtering by manufacturer, model, category, species, analyte,
    curve_model, and case-insensitive substring search on analyte name.
    Results can be sorted by any numeric metric column in asc/desc order.

    Args:
        criteria: FilterCriteria specifying which filters to apply.
        session: Optional SQLAlchemy session. If None, creates a new one.

    Returns:
        FilterResult containing matched records and metadata.
        If no records match, includes an informative empty_message.
    """
    own_session = session is None
    if own_session:
        session_gen = get_session()
        session = next(session_gen)

    try:
        # Build and execute query
        query = _build_filter_query(session, criteria)
        query = _apply_sorting(query, criteria)
        results = query.all()

        # Convert to FilteredRecord dataclass instances
        records = [_analyte_spec_to_filtered_record(r) for r in results]

        # Build empty message if no results
        empty_message = None
        if len(records) == 0:
            empty_message = _build_empty_result_message(session, criteria)

        return FilterResult(
            records=records,
            total_count=len(records),
            empty_message=empty_message,
        )
    finally:
        if own_session:
            session.close()


def reset_filters(session: Session | None = None) -> FilterResult:
    """Reset all filters and return the full unfiltered dataset.

    Args:
        session: Optional SQLAlchemy session. If None, creates a new one.

    Returns:
        FilterResult containing all records with no filters applied.
    """
    return filter_records(FilterCriteria(), session=session)
