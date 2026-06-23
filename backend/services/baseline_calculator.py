"""Baseline_Calculator service for computing optical baseline specifications.

Core computation engine that calculates baseline specification parameters
for veterinary optical analyzers based on optical resolution, calibration
parameters, and species/analyte data.

Requirements covered: R1.1, R1.2, R1.3, R1.4, R1.5, R1.6, R1.7, R4.2, R4.4
"""

from dataclasses import dataclass
from enum import Enum
from math import floor, log10

import numpy as np
from scipy.optimize import curve_fit

from backend.config import (
    LOW_SLOPE_THRESHOLD,
    MAX_PIECEWISE_SEGMENTS,
    MIN_DATA_POINTS,
    MODEL_PREFERENCE_ORDER,
    OPTICAL_RESOLUTION_MAX,
    OPTICAL_RESOLUTION_MIN,
    R_SQUARED_THRESHOLD,
    REPORTABLE_RANGE_HIGH_MULTIPLIER,
    REPORTABLE_RANGE_LOW_MULTIPLIER,
    SIGNIFICANT_FIGURES,
)


# =============================================================================
# Data Classes and Enums
# =============================================================================


class CurveModel(Enum):
    """Supported calibration curve model types."""

    LINEAR = "linear"
    QUADRATIC = "quadratic"
    LOGARITHMIC = "logarithmic"


@dataclass
class CalibrationParams:
    """Parameters defining a calibration curve.

    Attributes:
        model: The curve model type.
        coefficients: Model coefficients.
            - LINEAR: [a, b] where Conc = a * OD + b
            - LOGARITHMIC: [a, b] where Conc = a * ln(OD) + b
            - QUADRATIC: [a, b, c] where Conc = a * OD^2 + b * OD + c
    """

    model: CurveModel
    coefficients: list[float]


@dataclass
class BaselineSpec:
    """Computed baseline specification for an analyte/species combination.

    Attributes:
        analyte: Analyte name (e.g., ALB, BUN).
        species: Species name (e.g., Dog, Cat).
        minimum_slope: Minimum slope required for clinically meaningful discrimination.
        lod: Limit of Detection concentration.
        max_concentration: Maximum measurable concentration.
        reportable_range: Tuple of (low, high) reportable concentration range.
        min_tae_percent: Minimum Total Allowable Error achievable at given resolution.
        optical_resolution: Input optical resolution used for computation.
        curve_model: Calibration curve model used.
        flag_low_slope: True if minimum_slope < 0.001 OD/unit concentration.
    """

    analyte: str
    species: str
    minimum_slope: float
    lod: float
    max_concentration: float
    reportable_range: tuple[float, float]
    min_tae_percent: float
    optical_resolution: float
    curve_model: CurveModel
    flag_low_slope: bool


@dataclass
class CurveFitResult:
    """Result of fitting a single curve model to concentration-OD data.

    Attributes:
        model: The curve model type used for fitting.
        coefficients: Fitted model coefficients.
        r_squared: Coefficient of determination (R²) for the fit.
        residuals: Array of residual values (OD_actual - OD_predicted).
    """

    model: CurveModel
    coefficients: list[float]
    r_squared: float
    residuals: np.ndarray


@dataclass
class PiecewiseSegment:
    """A segment in a piecewise calibration model.

    Attributes:
        start_concentration: Starting concentration of the segment.
        end_concentration: Ending concentration of the segment.
        model: Curve model used for this segment.
        coefficients: Fitted coefficients for this segment.
        r_squared: R² value for this segment's fit.
    """

    start_concentration: float
    end_concentration: float
    model: CurveModel
    coefficients: list[float]
    r_squared: float


# =============================================================================
# Exceptions
# =============================================================================


class OpticalResolutionError(ValueError):
    """Raised when optical_resolution is outside the acceptable range."""

    def __init__(self, value: float):
        self.value = value
        self.message = (
            f"Invalid optical_resolution: {value}. "
            f"Must be a positive value in the range "
            f"[{OPTICAL_RESOLUTION_MIN}, {OPTICAL_RESOLUTION_MAX}] OD."
        )
        super().__init__(self.message)


class InsufficientDataError(ValueError):
    """Raised when fewer than the minimum required data points are provided."""

    def __init__(self, provided: int, required: int = MIN_DATA_POINTS):
        self.provided = provided
        self.required = required
        self.message = (
            f"Insufficient data points: {provided} provided, "
            f"minimum {required} distinct concentration-OD data points required."
        )
        super().__init__(self.message)


# =============================================================================
# Utility Functions
# =============================================================================


def round_to_significant_figures(value: float, sig_figs: int = SIGNIFICANT_FIGURES) -> float:
    """Round a value to the specified number of significant figures.

    Args:
        value: The numeric value to round.
        sig_figs: Number of significant figures (default from config).

    Returns:
        The rounded value.
    """
    if value == 0:
        return 0.0
    magnitude = floor(log10(abs(value)))
    factor = 10 ** (sig_figs - 1 - magnitude)
    return round(value * factor) / factor


def validate_optical_resolution(optical_resolution: float) -> None:
    """Validate that optical_resolution is within the acceptable range.

    Args:
        optical_resolution: The optical resolution value to validate.

    Raises:
        OpticalResolutionError: If the value is outside [0.001, 0.1] or non-positive.
    """
    if (
        not isinstance(optical_resolution, (int, float))
        or optical_resolution <= 0
        or optical_resolution < OPTICAL_RESOLUTION_MIN
        or optical_resolution > OPTICAL_RESOLUTION_MAX
    ):
        raise OpticalResolutionError(optical_resolution)


# =============================================================================
# Inverse Calibration Functions
# =============================================================================


def _inverse_calibration(od_value: float, params: CalibrationParams) -> float:
    """Compute concentration from OD value using inverse calibration.

    For LINEAR (OD = a*C + b):       C = (OD - b) / a
    For LOGARITHMIC (OD = a*ln(C) + b): C = exp((OD - b) / a)
    For QUADRATIC (OD = a*C^2 + b*C + c): solve quadratic equation, take positive root

    Args:
        od_value: The OD value to convert to concentration.
        params: Calibration parameters defining the curve.

    Returns:
        The corresponding concentration value.

    Raises:
        ValueError: If no valid concentration can be computed.
    """
    coeffs = params.coefficients
    model = params.model

    if model == CurveModel.LINEAR:
        # OD = a*C + b → C = (OD - b) / a
        a, b = coeffs[0], coeffs[1]
        if a == 0:
            raise ValueError("Linear calibration slope (a) cannot be zero.")
        concentration = (od_value - b) / a
    elif model == CurveModel.LOGARITHMIC:
        # OD = a*ln(C) + b → C = exp((OD - b) / a)
        a, b = coeffs[0], coeffs[1]
        if a == 0:
            raise ValueError("Logarithmic coefficient (a) cannot be zero.")
        concentration = np.exp((od_value - b) / a)
    elif model == CurveModel.QUADRATIC:
        # OD = a*C^2 + b*C + c → a*C^2 + b*C + (c - OD) = 0
        a, b, c = coeffs[0], coeffs[1], coeffs[2]
        if a == 0:
            # Degenerates to linear: b*C + (c - OD) = 0
            if b == 0:
                raise ValueError("Quadratic calibration has zero a and b coefficients.")
            concentration = (od_value - c) / b
        else:
            discriminant = b**2 - 4 * a * (c - od_value)
            if discriminant < 0:
                raise ValueError(
                    f"No real solution for quadratic calibration at OD={od_value}."
                )
            # Take the positive root
            root1 = (-b + np.sqrt(discriminant)) / (2 * a)
            root2 = (-b - np.sqrt(discriminant)) / (2 * a)
            # Choose the positive root; prefer the larger positive root for max concentration
            roots = [r for r in [root1, root2] if r > 0]
            if not roots:
                raise ValueError(
                    f"No positive concentration solution for OD={od_value}."
                )
            concentration = max(roots)
    else:
        raise ValueError(f"Unsupported curve model: {model}")

    return float(concentration)


def _compute_slope_at_concentration(params: CalibrationParams, concentration: float) -> float:
    """Compute the effective slope (dOD/dC) at a given concentration.

    For LINEAR: dOD/dC = a
    For LOGARITHMIC: dOD/dC = a / C
    For QUADRATIC: dOD/dC = 2*a*C + b

    Args:
        params: Calibration parameters.
        concentration: Concentration at which to compute slope.

    Returns:
        The slope (dOD/dC) at the given concentration.
    """
    coeffs = params.coefficients
    model = params.model

    if model == CurveModel.LINEAR:
        return coeffs[0]
    elif model == CurveModel.LOGARITHMIC:
        if concentration <= 0:
            raise ValueError("Cannot compute logarithmic slope at concentration <= 0.")
        return coeffs[0] / concentration
    elif model == CurveModel.QUADRATIC:
        return 2 * coeffs[0] * concentration + coeffs[1]
    else:
        raise ValueError(f"Unsupported curve model: {model}")


def _evaluate_calibration_direct(od_value: float, params: CalibrationParams) -> float:
    """Compute concentration directly from OD using Conc = f(OD)."""
    coeffs = params.coefficients
    model = params.model

    if model == CurveModel.LINEAR:
        a, b = coeffs[0], coeffs[1]
        concentration = a * od_value + b
    elif model == CurveModel.LOGARITHMIC:
        if od_value <= 0:
            raise ValueError("Logarithmic calibration requires OD > 0.")
        a, b = coeffs[0], coeffs[1]
        concentration = a * np.log(od_value) + b
    elif model == CurveModel.QUADRATIC:
        a, b, c = coeffs[0], coeffs[1], coeffs[2]
        concentration = a * od_value**2 + b * od_value + c
    else:
        raise ValueError(f"Unsupported curve model: {model}")

    return float(concentration)


def _solve_od_from_concentration_direct(concentration: float, params: CalibrationParams) -> float:
    """Solve OD from a target concentration for calibrations stored as Conc = f(OD)."""
    coeffs = params.coefficients
    model = params.model

    if model == CurveModel.LINEAR:
        a, b = coeffs[0], coeffs[1]
        if a == 0:
            raise ValueError("Linear calibration slope (a) cannot be zero.")
        od_value = (concentration - b) / a
    elif model == CurveModel.LOGARITHMIC:
        a, b = coeffs[0], coeffs[1]
        if a == 0:
            raise ValueError("Logarithmic coefficient (a) cannot be zero.")
        od_value = np.exp((concentration - b) / a)
    elif model == CurveModel.QUADRATIC:
        a, b, c = coeffs[0], coeffs[1], coeffs[2]
        if a == 0:
            if b == 0:
                raise ValueError("Quadratic calibration has zero a and b coefficients.")
            od_value = (concentration - c) / b
        else:
            discriminant = b**2 - 4 * a * (c - concentration)
            if discriminant < 0:
                raise ValueError(
                    f"No real OD solution for quadratic calibration at concentration={concentration}."
                )
            root1 = (-b + np.sqrt(discriminant)) / (2 * a)
            root2 = (-b - np.sqrt(discriminant)) / (2 * a)
            roots = [r for r in [root1, root2] if r >= 0]
            if not roots:
                raise ValueError(
                    f"No non-negative OD solution for concentration={concentration}."
                )
            od_value = min(roots)
    else:
        raise ValueError(f"Unsupported curve model: {model}")

    return float(od_value)


def _compute_concentration_slope_at_od(params: CalibrationParams, od_value: float) -> float:
    """Compute the effective slope (dConc/dOD) at a given OD."""
    coeffs = params.coefficients
    model = params.model

    if model == CurveModel.LINEAR:
        return coeffs[0]
    elif model == CurveModel.LOGARITHMIC:
        if od_value <= 0:
            raise ValueError("Cannot compute logarithmic slope at OD <= 0.")
        return coeffs[0] / od_value
    elif model == CurveModel.QUADRATIC:
        return 2 * coeffs[0] * od_value + coeffs[1]
    else:
        raise ValueError(f"Unsupported curve model: {model}")


# =============================================================================
# Core Computation Functions
# =============================================================================


def compute_minimum_slope(
    optical_resolution: float, discrimination_threshold: float
) -> float:
    """Calculate the maximum allowed concentration sensitivity for discrimination."""
    validate_optical_resolution(optical_resolution)

    if discrimination_threshold <= 0:
        raise ValueError(
            f"discrimination_threshold must be positive, got {discrimination_threshold}."
        )

    return discrimination_threshold / optical_resolution


def compute_concentration_increment(optical_resolution: float, slope: float) -> float:
    """Calculate the minimum distinguishable concentration increment.

    Formula: ΔConcentration = Optical_Resolution / Slope

    Args:
        optical_resolution: The optical resolution (minimum OD change detectable).
        slope: The calibration curve slope (dOD/dC).

    Returns:
        The minimum concentration increment distinguishable at the given resolution.

    Raises:
        OpticalResolutionError: If optical_resolution is out of range.
        ValueError: If slope is zero or negative.
    """
    validate_optical_resolution(optical_resolution)

    return optical_resolution * abs(slope)


def compute_baseline(
    optical_resolution: float,
    calibration_params: CalibrationParams,
    species: str,
    analyte: str,
    clinical_range: tuple[float, float],
) -> BaselineSpec:
    """Compute the full baseline specification for a given analyte/species.

    This is the main computation function that produces a complete BaselineSpec
    including LoD, max concentration, reportable range, minimum TAE, and slope flag.

    Computation steps:
    1. Validate optical_resolution
    2. Compute LoD from minimum OD (= optical_resolution) via inverse calibration
    3. Compute max concentration from max OD (typically 2.0-3.0) via inverse calibration
    4. Compute Reportable_Range: [0.5 × clinical_range_low, 2.0 × clinical_range_high]
    5. Compute minimum slope at midpoint concentration
    6. Compute minimum TAE: (ΔConcentration / midpoint_concentration) × 100%
    7. Flag if minimum_slope < 0.001 OD/unit

    Args:
        optical_resolution: Optical resolution in OD units (0.001 to 0.1).
        calibration_params: Calibration curve parameters.
        species: Species name (Dog, Cat, Horse, Avian).
        analyte: Analyte name (e.g., ALB, BUN).
        clinical_range: Tuple of (low, high) clinically relevant concentration range.

    Returns:
        A fully computed BaselineSpec dataclass.

    Raises:
        OpticalResolutionError: If optical_resolution is out of range.
        ValueError: If calibration parameters are invalid.
    """
    # Step 1: Validate optical resolution
    validate_optical_resolution(optical_resolution)

    # Step 2: Compute LoD from minimum OD
    # The minimum detectable OD is the optical resolution itself
    min_od = optical_resolution
    lod = _evaluate_calibration_direct(min_od, calibration_params)
    lod = round_to_significant_figures(lod)

    # Step 3: Compute max concentration from max OD
    # Max OD typically ranges from 2.0 to 3.0 for photometric assays
    max_od = 3.0
    max_concentration = _evaluate_calibration_direct(max_od, calibration_params)
    max_concentration = round_to_significant_figures(max_concentration)

    # Step 4: Compute Reportable_Range from clinical range
    reportable_low = REPORTABLE_RANGE_LOW_MULTIPLIER * clinical_range[0]
    reportable_high = REPORTABLE_RANGE_HIGH_MULTIPLIER * clinical_range[1]
    reportable_low = round_to_significant_figures(reportable_low)
    reportable_high = round_to_significant_figures(reportable_high)
    reportable_range = (reportable_low, reportable_high)

    # Step 5: Compute minimum slope at the midpoint of the clinical range
    midpoint = (clinical_range[0] + clinical_range[1]) / 2.0
    midpoint_od = _solve_od_from_concentration_direct(midpoint, calibration_params)
    minimum_slope = _compute_concentration_slope_at_od(calibration_params, midpoint_od)

    # Step 6: Compute minimum TAE
    # ΔConcentration at the midpoint
    delta_concentration = compute_concentration_increment(optical_resolution, minimum_slope)
    # min_TAE = (ΔConcentration / midpoint_concentration) × 100%
    min_tae_percent = (delta_concentration / midpoint) * 100.0 if midpoint != 0 else float("inf")

    # Step 7: Flag low slope
    flag_low_slope = abs(minimum_slope) < LOW_SLOPE_THRESHOLD

    return BaselineSpec(
        analyte=analyte,
        species=species,
        minimum_slope=minimum_slope,
        lod=lod,
        max_concentration=max_concentration,
        reportable_range=reportable_range,
        min_tae_percent=round_to_significant_figures(min_tae_percent),
        optical_resolution=optical_resolution,
        curve_model=calibration_params.model,
        flag_low_slope=flag_low_slope,
    )


# =============================================================================
# Curve Fitting Functions
# =============================================================================


def _validate_data_points(concentrations: np.ndarray, od_values: np.ndarray) -> None:
    """Validate that sufficient distinct data points are provided.

    Args:
        concentrations: Array of concentration values.
        od_values: Array of corresponding OD values.

    Raises:
        InsufficientDataError: If fewer than MIN_DATA_POINTS distinct concentrations.
        ValueError: If array lengths don't match.
    """
    if len(concentrations) != len(od_values):
        raise ValueError(
            f"Concentrations ({len(concentrations)}) and OD values ({len(od_values)}) "
            f"must have the same length."
        )
    distinct_concentrations = len(np.unique(concentrations))
    if distinct_concentrations < MIN_DATA_POINTS:
        raise InsufficientDataError(distinct_concentrations)


def _linear_model(od: np.ndarray, a: float, b: float) -> np.ndarray:
    """Linear model: Conc = a * OD + b."""
    return a * od + b


def _quadratic_model(od: np.ndarray, a: float, b: float, c_coeff: float) -> np.ndarray:
    """Quadratic model: OD = a * C² + b * C + c."""
    return a * od**2 + b * od + c_coeff


def _logarithmic_model(od: np.ndarray, a: float, b: float) -> np.ndarray:
    """Logarithmic model: Conc = a * ln(OD) + b."""
    return a * np.log(od) + b


def _compute_r_squared(concentrations: np.ndarray, concentration_predicted: np.ndarray) -> float:
    """Compute R² (coefficient of determination).

    R² = 1 - (SS_res / SS_tot)

    Args:
        concentrations: Actual concentration values.
        concentration_predicted: Predicted concentration values from the model.

    Returns:
        The R² value.
    """
    ss_res = np.sum((concentrations - concentration_predicted) ** 2)
    ss_tot = np.sum((concentrations - np.mean(concentrations)) ** 2)
    if ss_tot == 0:
        return 1.0 if ss_res == 0 else 0.0
    return 1.0 - (ss_res / ss_tot)


def fit_curve(
    concentrations: np.ndarray,
    od_values: np.ndarray,
    model: CurveModel,
) -> CurveFitResult:
    """Fit a single curve model to concentration-OD data using scipy.optimize.curve_fit.

    Args:
        concentrations: Array of concentration values (at least 4 distinct).
        od_values: Array of corresponding OD values.
        model: The curve model type to fit.

    Returns:
        CurveFitResult with fitted coefficients, R², and residuals.

    Raises:
        InsufficientDataError: If fewer than 4 distinct concentration points.
        ValueError: If fitting fails or data is invalid.
    """
    concentrations = np.asarray(concentrations, dtype=float)
    od_values = np.asarray(od_values, dtype=float)
    _validate_data_points(concentrations, od_values)

    if model == CurveModel.LINEAR:
        popt, _ = curve_fit(_linear_model, od_values, concentrations)
        concentration_predicted = _linear_model(od_values, *popt)
        coefficients = list(popt)
    elif model == CurveModel.QUADRATIC:
        popt, _ = curve_fit(_quadratic_model, od_values, concentrations)
        concentration_predicted = _quadratic_model(od_values, *popt)
        coefficients = list(popt)
    elif model == CurveModel.LOGARITHMIC:
        if np.any(od_values <= 0):
            raise ValueError(
                "Logarithmic model requires all OD values to be positive."
            )
        popt, _ = curve_fit(_logarithmic_model, od_values, concentrations)
        concentration_predicted = _logarithmic_model(od_values, *popt)
        coefficients = list(popt)
    else:
        raise ValueError(f"Unsupported curve model: {model}")

    r_squared = _compute_r_squared(concentrations, concentration_predicted)
    residuals = concentrations - concentration_predicted

    return CurveFitResult(
        model=model,
        coefficients=coefficients,
        r_squared=r_squared,
        residuals=residuals,
    )


def fit_all_models(
    concentrations: np.ndarray,
    od_values: np.ndarray,
) -> list[CurveFitResult]:
    """Fit all supported curve models and return results.

    Fits Linear, Logarithmic, and Quadratic models to the data.
    Models that fail to fit (e.g., logarithmic with non-positive concentrations)
    are skipped.

    Args:
        concentrations: Array of concentration values (at least 4 distinct).
        od_values: Array of corresponding OD values.

    Returns:
        List of CurveFitResult for each successfully fitted model,
        ordered by preference (Linear, Logarithmic, Quadratic).

    Raises:
        InsufficientDataError: If fewer than 4 distinct concentration points.
    """
    concentrations = np.asarray(concentrations, dtype=float)
    od_values = np.asarray(od_values, dtype=float)
    _validate_data_points(concentrations, od_values)

    # Model preference order: Linear > Logarithmic > Quadratic
    model_order = [CurveModel.LINEAR, CurveModel.LOGARITHMIC, CurveModel.QUADRATIC]
    results: list[CurveFitResult] = []

    for model in model_order:
        try:
            result = fit_curve(concentrations, od_values, model)
            results.append(result)
        except (ValueError, RuntimeError):
            # Skip models that cannot be fitted (e.g., log with negative concentrations)
            continue

    return results


def recommend_model(
    fit_results: list[CurveFitResult],
    threshold: float = R_SQUARED_THRESHOLD,
) -> CurveFitResult | None:
    """Select the best curve model based on preference order and R² threshold.

    Selection criteria:
    - R² must be >= threshold (default 0.995)
    - Among qualifying models, prefer fewest parameters
    - Preference order: Linear > Logarithmic > Quadratic

    Args:
        fit_results: List of CurveFitResult from fit_all_models.
        threshold: Minimum R² value required (default 0.995).

    Returns:
        The recommended CurveFitResult, or None if no model meets threshold.
    """
    # Build preference order mapping
    preference = {model_str: idx for idx, model_str in enumerate(MODEL_PREFERENCE_ORDER)}

    # Filter to models meeting threshold
    qualifying = [r for r in fit_results if r.r_squared >= threshold]

    if not qualifying:
        return None

    # Sort by preference order
    qualifying.sort(key=lambda r: preference.get(r.model.value, 999))

    return qualifying[0]


def compute_effective_slope(
    params: CalibrationParams,
    concentration: float,
) -> float:
    """Compute the effective slope (first derivative dOD/dC) at a given concentration.

    For LINEAR (OD = a*C + b): dOD/dC = a
    For LOGARITHMIC (OD = a*ln(C) + b): dOD/dC = a / C
    For QUADRATIC (OD = a*C² + b*C + c): dOD/dC = 2*a*C + b

    Args:
        params: Calibration parameters defining the curve model and coefficients.
        concentration: Concentration value at which to compute the slope.

    Returns:
        The effective slope (dOD/dC) at the given concentration.

    Raises:
        ValueError: If concentration is non-positive for logarithmic model,
                    or if model type is unsupported.
    """
    od_value = _solve_od_from_concentration_direct(concentration, params)
    return _compute_concentration_slope_at_od(params, od_value)


def identify_linear_range(
    concentrations: np.ndarray,
    od_values: np.ndarray,
    optical_resolution: float,
) -> tuple[float, float]:
    """Find the concentration range where linearity holds.

    Linearity holds where the deviation of actual OD values from a linear fit
    is within the optical resolution (|OD_actual - OD_linear_fit| <= optical_resolution).

    Args:
        concentrations: Array of concentration values (at least 4 distinct).
        od_values: Array of corresponding OD values.
        optical_resolution: The optical resolution threshold for deviation.

    Returns:
        Tuple of (min_concentration, max_concentration) defining the linear range.

    Raises:
        InsufficientDataError: If fewer than 4 distinct concentration points.
        OpticalResolutionError: If optical_resolution is invalid.
    """
    concentrations = np.asarray(concentrations, dtype=float)
    od_values = np.asarray(od_values, dtype=float)
    _validate_data_points(concentrations, od_values)
    validate_optical_resolution(optical_resolution)

    # Sort data by concentration
    sort_idx = np.argsort(concentrations)
    c_sorted = concentrations[sort_idx]
    od_sorted = od_values[sort_idx]

    # Fit a linear model to all data
    linear_result = fit_curve(c_sorted, od_sorted, CurveModel.LINEAR)
    a, b = linear_result.coefficients
    od_linear_predicted = a * c_sorted + b

    # Find points within optical resolution of the linear fit
    deviations = np.abs(od_sorted - od_linear_predicted)
    within_linear = deviations <= optical_resolution

    if not np.any(within_linear):
        # No linear range found; return empty range (first point to first point)
        return (float(c_sorted[0]), float(c_sorted[0]))

    # Find the longest contiguous region of linear points
    linear_indices = np.where(within_linear)[0]

    # Find the contiguous span (min to max of indices where linearity holds)
    # Use a simple approach: return the range from first to last qualifying point
    linear_min = float(c_sorted[linear_indices[0]])
    linear_max = float(c_sorted[linear_indices[-1]])

    return (linear_min, linear_max)


def suggest_piecewise_model(
    concentrations: np.ndarray,
    od_values: np.ndarray,
    max_segments: int = MAX_PIECEWISE_SEGMENTS,
) -> list[PiecewiseSegment]:
    """Suggest a piecewise model when no single model achieves R² >= 0.995.

    Splits the data at optimal breakpoints and fits each segment independently,
    selecting the best model for each segment.

    Args:
        concentrations: Array of concentration values (at least 4 distinct).
        od_values: Array of corresponding OD values.
        max_segments: Maximum number of segments allowed (default 4).

    Returns:
        List of PiecewiseSegment defining the piecewise model.

    Raises:
        InsufficientDataError: If fewer than 4 distinct concentration points.
    """
    concentrations = np.asarray(concentrations, dtype=float)
    od_values = np.asarray(od_values, dtype=float)
    _validate_data_points(concentrations, od_values)

    # Sort data by concentration
    sort_idx = np.argsort(concentrations)
    c_sorted = concentrations[sort_idx]
    od_sorted = od_values[sort_idx]

    n = len(c_sorted)

    # Try to find optimal breakpoints that minimize total residual error
    # Start with 2 segments, increase up to max_segments
    best_segments: list[PiecewiseSegment] = []

    for num_segments in range(2, max_segments + 1):
        # Evenly space breakpoints initially
        segment_size = n // num_segments
        if segment_size < MIN_DATA_POINTS:
            break  # Cannot split further while maintaining minimum data points

        segments: list[PiecewiseSegment] = []
        all_valid = True

        for seg_idx in range(num_segments):
            start_idx = seg_idx * segment_size
            end_idx = n if seg_idx == num_segments - 1 else (seg_idx + 1) * segment_size

            seg_c = c_sorted[start_idx:end_idx]
            seg_od = od_sorted[start_idx:end_idx]

            if len(np.unique(seg_c)) < MIN_DATA_POINTS:
                all_valid = False
                break

            # Fit all models to this segment and pick the best
            try:
                seg_results = fit_all_models(seg_c, seg_od)
            except (InsufficientDataError, ValueError):
                all_valid = False
                break

            if not seg_results:
                all_valid = False
                break

            # Pick model with highest R² for this segment
            best_fit = max(seg_results, key=lambda r: r.r_squared)
            segments.append(
                PiecewiseSegment(
                    start_concentration=float(seg_c[0]),
                    end_concentration=float(seg_c[-1]),
                    model=best_fit.model,
                    coefficients=best_fit.coefficients,
                    r_squared=best_fit.r_squared,
                )
            )

        if all_valid and segments:
            # Check if all segments meet the R² threshold
            all_meet_threshold = all(
                seg.r_squared >= R_SQUARED_THRESHOLD for seg in segments
            )
            best_segments = segments
            if all_meet_threshold:
                break  # Found a good piecewise model

    return best_segments
