"""Uncertainty Analyzer service for influence factor computation and uncertainty budgeting.

Quantifies how wavelength selection, optical path length, temperature variation,
reagent stability, and matrix effects contribute to measurement uncertainty in
baseline specification calculations.

Requirements covered: R3.1, R3.2, R3.3, R3.5
"""

from dataclasses import dataclass, field
from enum import Enum

import numpy as np


# =============================================================================
# Enums and Data Classes
# =============================================================================


class InfluencingFactor(Enum):
    """Enumeration of factors that influence OD-concentration relationship."""

    WAVELENGTH = "wavelength_selection"
    PATH_LENGTH = "optical_path_length"
    TEMPERATURE = "temperature_variation"
    REAGENT_STABILITY = "reagent_stability"
    MATRIX_EFFECTS = "matrix_effects"


class CurveModel(Enum):
    """Calibration curve model types (compatible with baseline_calculator)."""

    LINEAR = "linear"
    QUADRATIC = "quadratic"
    LOGARITHMIC = "logarithmic"


@dataclass
class CalibrationParams:
    """Calibration curve parameters (compatible with baseline_calculator).

    For linear: coefficients = [slope, intercept] → OD = slope * C + intercept
    For quadratic: coefficients = [a, b, c] → OD = a*C² + b*C + c
    For logarithmic: coefficients = [a, b] → OD = a*ln(C) + b
    """

    model: CurveModel
    coefficients: list[float]


@dataclass
class FactorInput:
    """Input data for a single influencing factor."""

    factor: InfluencingFactor
    value: float | None  # None indicates missing data
    unit: str
    additional_params: dict = field(default_factory=dict)


@dataclass
class FactorContribution:
    """Computed contribution of a single factor to total uncertainty."""

    factor: InfluencingFactor
    uncertainty_percent: float
    rank: int
    most_affected_range: tuple[float, float]  # concentration range most affected
    status: str  # "computed" or "missing_data"


@dataclass
class UncertaintyBudget:
    """Combined uncertainty budget incorporating all influencing factors.

    Attributes:
        factors: List of all factor contributions (computed and missing).
        combined_uncertainty_percent: RSS combination of computed factors, as percentage of measured concentration.
        excluded_factors: List of factors excluded due to missing data.
        warnings: List of warning messages (e.g., for excluded factors).
    """

    factors: list[FactorContribution]
    combined_uncertainty_percent: float
    excluded_factors: list[InfluencingFactor]
    warnings: list[str]


@dataclass
class TemperatureDriftResult:
    """Result of temperature drift computation."""

    od_drift_per_degree: float
    concentration_error_percent: float


@dataclass
class ReagentDriftResult:
    """Result of reagent drift computation."""

    max_od_drift: float
    additional_tae_percent: float


# =============================================================================
# Default Parameters
# =============================================================================

# Temperature coefficients (OD change per degree C per OD unit) for common analytes.
# Typical photometric systems show 0.001-0.005 OD/°C drift.
DEFAULT_TEMPERATURE_COEFFICIENT: float = 0.002

# Default wavelength sensitivity: percent error per nm offset from optimal wavelength.
# Typical range is 0.5-2% per nm for biochemistry assays.
DEFAULT_WAVELENGTH_SENSITIVITY_PER_NM: float = 1.0

# Default matrix effect bias: typical percentage bias from reference method.
DEFAULT_MATRIX_EFFECT_BIAS_PERCENT: float = 2.0


# =============================================================================
# Core Computation Functions
# =============================================================================


def _get_slope(calibration_params: CalibrationParams, concentration: float | None = None) -> float:
    """Extract or compute the effective slope from calibration parameters.

    For linear models, the slope is the first coefficient.
    For non-linear models, computes dOD/dC at the given concentration.

    Args:
        calibration_params: The calibration curve parameters.
        concentration: Required for non-linear models. If None, uses midpoint assumption.

    Returns:
        The effective slope (dOD/dC) at the given concentration.
    """
    coeffs = calibration_params.coefficients
    model = calibration_params.model

    if model == CurveModel.LINEAR:
        # OD = a*C + b → dOD/dC = a
        return coeffs[0]
    elif model == CurveModel.QUADRATIC:
        # OD = a*C² + b*C + c → dOD/dC = 2a*C + b
        if concentration is None:
            concentration = 1.0  # fallback
        return 2.0 * coeffs[0] * concentration + coeffs[1]
    elif model == CurveModel.LOGARITHMIC:
        # OD = a*ln(C) + b → dOD/dC = a/C
        if concentration is None or concentration <= 0:
            concentration = 1.0  # fallback to avoid division by zero
        return coeffs[0] / concentration
    else:
        # Default to first coefficient
        return coeffs[0]


def _solve_od_from_concentration_direct(
    calibration_params: CalibrationParams, concentration: float
) -> float:
    """Solve OD from concentration for calibrations stored canonically as Conc = f(OD)."""
    coeffs = calibration_params.coefficients
    model = calibration_params.model

    if model == CurveModel.LINEAR:
        slope, intercept = coeffs[0], coeffs[1]
        if slope == 0:
            raise ValueError("Linear calibration slope cannot be zero.")
        return (concentration - intercept) / slope
    if model == CurveModel.QUADRATIC:
        a, b, c = coeffs[0], coeffs[1], coeffs[2]
        if a == 0:
            if b == 0:
                raise ValueError("Quadratic calibration has zero a and b coefficients.")
            return (concentration - c) / b
        discriminant = b**2 - 4 * a * (c - concentration)
        if discriminant < 0:
            raise ValueError("No real OD solution for the provided concentration.")
        root1 = (-b + np.sqrt(discriminant)) / (2 * a)
        root2 = (-b - np.sqrt(discriminant)) / (2 * a)
        roots = [r for r in [root1, root2] if r >= 0]
        if not roots:
            raise ValueError("No non-negative OD solution for the provided concentration.")
        return min(roots)
    if model == CurveModel.LOGARITHMIC:
        a, b = coeffs[0], coeffs[1]
        if a == 0:
            raise ValueError("Logarithmic coefficient cannot be zero.")
        return float(np.exp((concentration - b) / a))

    return 1.0


def _get_concentration_slope(calibration_params: CalibrationParams, concentration: float | None = None) -> float:
    """Compute the effective slope dConc/dOD from calibration parameters."""
    coeffs = calibration_params.coefficients
    model = calibration_params.model

    if model == CurveModel.LINEAR:
        return coeffs[0]

    if concentration is None or concentration <= 0:
        concentration = 1.0

    od_value = _solve_od_from_concentration_direct(calibration_params, concentration)

    if model == CurveModel.QUADRATIC:
        return 2.0 * coeffs[0] * od_value + coeffs[1]
    if model == CurveModel.LOGARITHMIC:
        return coeffs[0] / od_value

    return coeffs[0]


def _get_midpoint_concentration(calibration_params: CalibrationParams) -> float:
    """Estimate a midpoint concentration from calibration parameters.

    Uses the calibration to estimate where measured concentration is
    typically centered. Defaults to 10.0 if not derivable.
    """
    # For a typical assay, midpoint is where OD is moderate.
    # Use a reasonable default for computation purposes.
    return 10.0


def compute_temperature_drift(
    temp_range: tuple[float, float],
    analyte: str,
    calibration_params: CalibrationParams,
    temperature_coefficient: float | None = None,
    measured_concentration: float | None = None,
) -> TemperatureDriftResult:
    """Compute OD drift due to temperature variation and its concentration error impact.

    The temperature drift is computed as:
        OD_drift_per_degree = temperature_coefficient × slope
        concentration_error = (OD_drift_per_degree × ΔT) / slope
        concentration_error_percent = concentration_error / measured_concentration × 100

    Args:
        temp_range: (min_temp, max_temp) in degrees Celsius.
        analyte: Name of the analyte (for potential analyte-specific coefficients).
        calibration_params: Calibration curve parameters.
        temperature_coefficient: OD drift coefficient per degree C. If None, uses default.
        measured_concentration: Concentration at which to evaluate. If None, uses midpoint.

    Returns:
        TemperatureDriftResult with OD drift per degree and concentration error percentage.
    """
    if temperature_coefficient is None:
        temperature_coefficient = DEFAULT_TEMPERATURE_COEFFICIENT

    if measured_concentration is None:
        measured_concentration = _get_midpoint_concentration(calibration_params)

    # Ensure measured_concentration is positive to avoid division by zero
    if measured_concentration <= 0:
        measured_concentration = 1.0

    slope = _get_concentration_slope(calibration_params, measured_concentration)

    # Avoid division by zero if slope is effectively zero
    if abs(slope) < 1e-12:
        return TemperatureDriftResult(
            od_drift_per_degree=0.0,
            concentration_error_percent=0.0,
        )

    # Temperature range
    delta_t = abs(temp_range[1] - temp_range[0])

    # OD drift per degree: temperature_coefficient × slope
    od_value = _solve_od_from_concentration_direct(calibration_params, measured_concentration)
    od_drift_per_degree = temperature_coefficient * abs(od_value)

    # Concentration error from temperature drift:
    # (OD_drift_per_degree × ΔT) / slope → concentration error in units
    concentration_error = (od_drift_per_degree * delta_t) * abs(slope)

    # Express as percentage of measured concentration
    concentration_error_percent = (concentration_error / measured_concentration) * 100.0

    return TemperatureDriftResult(
        od_drift_per_degree=od_drift_per_degree,
        concentration_error_percent=concentration_error_percent,
    )


def apply_beer_lambert(
    path_length_mm: float,
    extinction_coeff: float,
    concentration: float,
) -> float:
    """Apply Beer-Lambert Law to compute expected optical density (absorbance).

    Formula: A = ε × l × C
    Where:
        A = absorbance (OD)
        ε = molar extinction coefficient (L/(mol·cm))
        l = path length in cm (path_length_mm / 10)
        C = concentration (mol/L or consistent units)

    Args:
        path_length_mm: Optical path length in millimeters.
        extinction_coeff: Molar extinction coefficient (ε).
        concentration: Analyte concentration in consistent units.

    Returns:
        Expected optical density (absorbance).

    Raises:
        ValueError: If path_length_mm or extinction_coeff is negative.
    """
    if path_length_mm < 0:
        raise ValueError("path_length_mm must be non-negative")
    if extinction_coeff < 0:
        raise ValueError("extinction_coeff must be non-negative")

    # Convert mm to cm for Beer-Lambert
    path_length_cm = path_length_mm / 10.0

    return extinction_coeff * path_length_cm * concentration


def compute_reagent_drift(
    stability_days: int,
    drift_rate_per_day: float,
    calibration_params: CalibrationParams | None = None,
    midpoint_concentration: float | None = None,
) -> ReagentDriftResult:
    """Estimate maximum OD drift over a reagent stability period and its TAE contribution.

    Formulas:
        max_OD_drift = drift_rate_per_day × stability_days
        additional_TAE_percent = (max_OD_drift / slope) / midpoint_concentration × 100

    Args:
        stability_days: Number of days of reagent stability.
        drift_rate_per_day: OD drift rate per day (absolute value).
        calibration_params: Calibration parameters to extract slope. If None, uses default slope.
        midpoint_concentration: Midpoint concentration for TAE calculation. If None, uses default.

    Returns:
        ReagentDriftResult with max OD drift and additional TAE contribution in percentage points.
    """
    max_od_drift = abs(drift_rate_per_day) * stability_days

    # Compute additional TAE contribution
    if calibration_params is not None:
        if midpoint_concentration is None:
            midpoint_concentration = _get_midpoint_concentration(calibration_params)
        slope = abs(_get_concentration_slope(calibration_params, midpoint_concentration))
    else:
        slope = 0.01  # Default slope assumption
        if midpoint_concentration is None:
            midpoint_concentration = 10.0

    # Guard against division by zero
    if slope < 1e-12 or midpoint_concentration <= 0:
        return ReagentDriftResult(
            max_od_drift=max_od_drift,
            additional_tae_percent=0.0,
        )

    # Additional TAE = (max_OD_drift / slope) / midpoint_concentration × 100
    concentration_drift = max_od_drift * slope
    additional_tae_percent = (concentration_drift / midpoint_concentration) * 100.0

    return ReagentDriftResult(
        max_od_drift=max_od_drift,
        additional_tae_percent=additional_tae_percent,
    )


def compute_wavelength_contribution(
    wavelength_offset_nm: float,
    sensitivity_per_nm: float | None = None,
    reportable_range: tuple[float, float] | None = None,
) -> FactorContribution:
    """Compute the uncertainty contribution from wavelength selection.

    Wavelength sensitivity is typically 0.5-2% per nm offset from the optimal
    wavelength for the analyte's absorption peak.

    Args:
        wavelength_offset_nm: Deviation from optimal wavelength in nm.
        sensitivity_per_nm: Percent uncertainty per nm offset. Defaults to 1.0%/nm.
        reportable_range: Concentration range most affected. Defaults to (0.0, 0.0).

    Returns:
        FactorContribution for wavelength selection.
    """
    if sensitivity_per_nm is None:
        sensitivity_per_nm = DEFAULT_WAVELENGTH_SENSITIVITY_PER_NM

    if reportable_range is None:
        reportable_range = (0.0, 0.0)

    uncertainty_percent = abs(wavelength_offset_nm) * sensitivity_per_nm

    return FactorContribution(
        factor=InfluencingFactor.WAVELENGTH,
        uncertainty_percent=uncertainty_percent,
        rank=0,  # To be assigned after ranking all factors
        most_affected_range=reportable_range,
        status="computed",
    )


def compute_matrix_effects_contribution(
    bias_percent: float | None = None,
    reportable_range: tuple[float, float] | None = None,
) -> FactorContribution:
    """Compute the uncertainty contribution from matrix effects.

    Matrix effects are typically expressed as a percentage bias from the
    reference method, accounting for interferences from sample matrix components.

    Args:
        bias_percent: Percentage bias due to matrix effects. Defaults to 2.0%.
        reportable_range: Concentration range most affected. Defaults to (0.0, 0.0).

    Returns:
        FactorContribution for matrix effects.
    """
    if bias_percent is None:
        bias_percent = DEFAULT_MATRIX_EFFECT_BIAS_PERCENT

    if reportable_range is None:
        reportable_range = (0.0, 0.0)

    return FactorContribution(
        factor=InfluencingFactor.MATRIX_EFFECTS,
        uncertainty_percent=abs(bias_percent),
        rank=0,  # To be assigned after ranking all factors
        most_affected_range=reportable_range,
        status="computed",
    )


def compute_path_length_contribution(
    path_length_mm: float,
    extinction_coeff: float,
    concentration: float,
    nominal_od: float,
    path_length_tolerance_mm: float = 0.1,
    reportable_range: tuple[float, float] | None = None,
) -> FactorContribution:
    """Compute the uncertainty contribution from optical path length variation.

    Uses Beer-Lambert scaling: a path length variation proportionally scales OD.
    The uncertainty is expressed as a percentage of the nominal OD measurement.

    Args:
        path_length_mm: Nominal optical path length in mm.
        extinction_coeff: Molar extinction coefficient.
        concentration: Analyte concentration.
        nominal_od: Nominal OD at this concentration.
        path_length_tolerance_mm: Path length manufacturing tolerance in mm.
        reportable_range: Concentration range most affected.

    Returns:
        FactorContribution for optical path length.
    """
    if reportable_range is None:
        reportable_range = (0.0, 0.0)

    if path_length_mm <= 0 or nominal_od <= 0:
        return FactorContribution(
            factor=InfluencingFactor.PATH_LENGTH,
            uncertainty_percent=0.0,
            rank=0,
            most_affected_range=reportable_range,
            status="computed",
        )

    # Path length uncertainty as percentage = (tolerance / nominal) × 100
    uncertainty_percent = (path_length_tolerance_mm / path_length_mm) * 100.0

    return FactorContribution(
        factor=InfluencingFactor.PATH_LENGTH,
        uncertainty_percent=uncertainty_percent,
        rank=0,
        most_affected_range=reportable_range,
        status="computed",
    )


def compute_all_factor_contributions(
    factor_inputs: list[FactorInput],
    calibration_params: CalibrationParams,
    analyte: str = "",
    reportable_range: tuple[float, float] | None = None,
) -> list[FactorContribution]:
    """Compute individual contributions for all provided factors.

    For factors with missing data (value is None), returns a contribution
    with status="missing_data" and uncertainty_percent=0.0.

    Args:
        factor_inputs: List of factor input specifications.
        calibration_params: Calibration parameters for slope-dependent calculations.
        analyte: Analyte name for context-specific calculations.
        reportable_range: Overall reportable range for the analyte.

    Returns:
        List of FactorContribution objects, one per input factor.
    """
    if reportable_range is None:
        reportable_range = (0.0, 0.0)

    contributions: list[FactorContribution] = []

    for fi in factor_inputs:
        if fi.value is None:
            # Missing data — exclude from computation
            contributions.append(FactorContribution(
                factor=fi.factor,
                uncertainty_percent=0.0,
                rank=0,
                most_affected_range=reportable_range,
                status="missing_data",
            ))
            continue

        if fi.factor == InfluencingFactor.TEMPERATURE:
            temp_min = fi.additional_params.get("temp_range_min", 20.0)
            temp_max = fi.additional_params.get("temp_range_max", 37.0)
            temp_coeff = fi.additional_params.get("temperature_coefficient", None)
            measured_conc = fi.additional_params.get("measured_concentration", None)

            result = compute_temperature_drift(
                temp_range=(temp_min, temp_max),
                analyte=analyte,
                calibration_params=calibration_params,
                temperature_coefficient=temp_coeff,
                measured_concentration=measured_conc,
            )
            contributions.append(FactorContribution(
                factor=fi.factor,
                uncertainty_percent=result.concentration_error_percent,
                rank=0,
                most_affected_range=reportable_range,
                status="computed",
            ))

        elif fi.factor == InfluencingFactor.PATH_LENGTH:
            path_length_mm = fi.value
            extinction_coeff = fi.additional_params.get("extinction_coeff", 1.0)
            concentration = fi.additional_params.get("concentration", 10.0)
            tolerance = fi.additional_params.get("path_length_tolerance_mm", 0.1)
            nominal_od = apply_beer_lambert(path_length_mm, extinction_coeff, concentration)

            contrib = compute_path_length_contribution(
                path_length_mm=path_length_mm,
                extinction_coeff=extinction_coeff,
                concentration=concentration,
                nominal_od=nominal_od,
                path_length_tolerance_mm=tolerance,
                reportable_range=reportable_range,
            )
            contributions.append(contrib)

        elif fi.factor == InfluencingFactor.WAVELENGTH:
            wavelength_offset = fi.value
            sensitivity = fi.additional_params.get("sensitivity_per_nm", None)
            contrib = compute_wavelength_contribution(
                wavelength_offset_nm=wavelength_offset,
                sensitivity_per_nm=sensitivity,
                reportable_range=reportable_range,
            )
            contributions.append(contrib)

        elif fi.factor == InfluencingFactor.REAGENT_STABILITY:
            stability_days = int(fi.value)
            drift_rate = fi.additional_params.get("drift_rate_per_day", 0.001)
            midpoint_conc = fi.additional_params.get("midpoint_concentration", None)

            result = compute_reagent_drift(
                stability_days=stability_days,
                drift_rate_per_day=drift_rate,
                calibration_params=calibration_params,
                midpoint_concentration=midpoint_conc,
            )
            contributions.append(FactorContribution(
                factor=fi.factor,
                uncertainty_percent=result.additional_tae_percent,
                rank=0,
                most_affected_range=reportable_range,
                status="computed",
            ))

        elif fi.factor == InfluencingFactor.MATRIX_EFFECTS:
            bias_percent = fi.value
            contrib = compute_matrix_effects_contribution(
                bias_percent=bias_percent,
                reportable_range=reportable_range,
            )
            contributions.append(contrib)

        else:
            # Unknown factor type — mark as missing
            contributions.append(FactorContribution(
                factor=fi.factor,
                uncertainty_percent=0.0,
                rank=0,
                most_affected_range=reportable_range,
                status="missing_data",
            ))

    # Compute combined uncertainty (RSS) for percentage calculation
    computed_contributions = [c for c in contributions if c.status == "computed"]
    combined_rss = np.sqrt(sum(c.uncertainty_percent ** 2 for c in computed_contributions))

    # Express each factor's contribution as percentage of total combined uncertainty
    # and assign rank order by magnitude
    if combined_rss > 0:
        for c in contributions:
            if c.status == "computed":
                # Percentage of total: (individual² / combined²) × 100
                c.uncertainty_percent = c.uncertainty_percent  # Keep absolute value
    
    # Assign ranks by contribution magnitude (1 = highest contribution)
    sorted_computed = sorted(
        [c for c in contributions if c.status == "computed"],
        key=lambda x: x.uncertainty_percent,
        reverse=True,
    )
    for rank_idx, c in enumerate(sorted_computed, start=1):
        c.rank = rank_idx

    # Assign rank 0 for missing data factors
    for c in contributions:
        if c.status == "missing_data":
            c.rank = 0

    return contributions


def compute_factor_percentage_of_total(
    contributions: list[FactorContribution],
) -> dict[InfluencingFactor, float]:
    """Express each factor's contribution as percentage of total combined uncertainty.

    Uses the formula: percentage = (individual_uncertainty² / combined_uncertainty²) × 100

    Args:
        contributions: List of computed factor contributions.

    Returns:
        Dict mapping each factor to its percentage share of total uncertainty.
    """
    computed = [c for c in contributions if c.status == "computed"]
    sum_of_squares = sum(c.uncertainty_percent ** 2 for c in computed)

    if sum_of_squares <= 0:
        return {c.factor: 0.0 for c in computed}

    return {
        c.factor: (c.uncertainty_percent ** 2 / sum_of_squares) * 100.0
        for c in computed
    }


# =============================================================================
# Combined Uncertainty Budget and Sensitivity Analysis
# =============================================================================


def compute_combined_uncertainty(
    factor_inputs: list[FactorInput],
    analyte: str,
    calibration_params: CalibrationParams,
    reportable_range: tuple[float, float] | None = None,
) -> UncertaintyBudget:
    """Compute combined uncertainty budget using RSS combination of all available factors.

    Calls compute_all_factor_contributions to get individual contributions, then
    combines them using root-sum-square (RSS): combined = sqrt(sum(u_i²)).
    Factors with missing data are excluded from RSS but included in the output
    with "missing_data" status and appropriate warnings.

    Args:
        factor_inputs: List of factor input specifications.
        analyte: Analyte name for context-specific calculations.
        calibration_params: Calibration parameters for slope-dependent calculations.
        reportable_range: Overall reportable range for the analyte.

    Returns:
        UncertaintyBudget with combined uncertainty, factor details, exclusions, and warnings.

    Requirements covered: R3.1, R3.4, R3.6, R3.7
    """
    if reportable_range is None:
        reportable_range = (0.0, 0.0)

    # Compute individual factor contributions
    contributions = compute_all_factor_contributions(
        factor_inputs=factor_inputs,
        calibration_params=calibration_params,
        analyte=analyte,
        reportable_range=reportable_range,
    )

    # Separate computed vs missing factors
    computed_factors = [c for c in contributions if c.status == "computed"]
    missing_factors = [c for c in contributions if c.status == "missing_data"]

    # RSS combination: sqrt(sum of squares of individual uncertainty percentages)
    combined_uncertainty_percent = float(
        np.sqrt(sum(c.uncertainty_percent ** 2 for c in computed_factors))
    )

    # Build excluded factors list
    excluded_factors = [c.factor for c in missing_factors]

    # Generate warnings for excluded factors
    warnings: list[str] = []
    if excluded_factors:
        factor_names = [f.value for f in excluded_factors]
        warnings.append(
            f"The following factors were excluded due to missing data: "
            f"{', '.join(factor_names)}. Combined uncertainty reflects only "
            f"the {len(computed_factors)} computed factor(s)."
        )

    return UncertaintyBudget(
        factors=contributions,
        combined_uncertainty_percent=combined_uncertainty_percent,
        excluded_factors=excluded_factors,
        warnings=warnings,
    )


def generate_sensitivity_table(
    budget: UncertaintyBudget,
) -> list[dict]:
    """Generate a ranked sensitivity analysis table from an uncertainty budget.

    Returns a list of dictionaries, one per computed factor, with columns:
    - factor_name: Human-readable name of the influencing factor
    - individual_uncertainty_percent: The factor's individual uncertainty contribution (%)
    - rank_order: Rank by contribution magnitude (1 = highest)
    - most_affected_range: Concentration range most affected (tuple as string)

    Missing-data factors are included at the end with uncertainty of 0 and rank 0.

    Args:
        budget: An UncertaintyBudget produced by compute_combined_uncertainty.

    Returns:
        List of dicts representing the sensitivity table rows, sorted by rank order.

    Requirements covered: R3.6
    """
    table: list[dict] = []

    # Process computed factors first (sorted by rank)
    computed = sorted(
        [f for f in budget.factors if f.status == "computed"],
        key=lambda x: x.rank,
    )
    for factor in computed:
        table.append({
            "factor_name": factor.factor.value,
            "individual_uncertainty_percent": round(factor.uncertainty_percent, 4),
            "rank_order": factor.rank,
            "most_affected_range": factor.most_affected_range,
        })

    # Append missing-data factors at the end
    missing = [f for f in budget.factors if f.status == "missing_data"]
    for factor in missing:
        table.append({
            "factor_name": factor.factor.value,
            "individual_uncertainty_percent": 0.0,
            "rank_order": 0,
            "most_affected_range": factor.most_affected_range,
        })

    return table
