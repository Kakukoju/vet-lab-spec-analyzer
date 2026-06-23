"""Unit tests for the Baseline_Calculator service under Conc = f(OD)."""

import math

import pytest

from backend.services.baseline_calculator import (
    BaselineSpec,
    CalibrationParams,
    CurveModel,
    OpticalResolutionError,
    compute_baseline,
    compute_concentration_increment,
    compute_minimum_slope,
    round_to_significant_figures,
    validate_optical_resolution,
)


class TestValidateOpticalResolution:
    def test_valid_range(self):
        validate_optical_resolution(0.001)
        validate_optical_resolution(0.01)
        validate_optical_resolution(0.1)

    def test_invalid_range(self):
        with pytest.raises(OpticalResolutionError):
            validate_optical_resolution(0.0)
        with pytest.raises(OpticalResolutionError):
            validate_optical_resolution(0.0001)
        with pytest.raises(OpticalResolutionError):
            validate_optical_resolution(0.2)


class TestComputeMinimumSlope:
    def test_basic_calculation(self):
        assert compute_minimum_slope(0.01, 1.0) == pytest.approx(100.0)

    def test_small_threshold(self):
        assert compute_minimum_slope(0.01, 0.1) == pytest.approx(10.0)

    def test_large_threshold(self):
        assert compute_minimum_slope(0.01, 10.0) == pytest.approx(1000.0)

    def test_rejects_invalid_inputs(self):
        with pytest.raises(OpticalResolutionError):
            compute_minimum_slope(0.5, 1.0)
        with pytest.raises(ValueError):
            compute_minimum_slope(0.01, 0.0)


class TestComputeConcentrationIncrement:
    def test_basic_calculation(self):
        assert compute_concentration_increment(0.01, 0.1) == pytest.approx(0.001)

    def test_high_slope(self):
        assert compute_concentration_increment(0.01, 1.0) == pytest.approx(0.01)

    def test_negative_slope_uses_absolute_value(self):
        assert compute_concentration_increment(0.01, -0.1) == pytest.approx(0.001)

    def test_rejects_invalid_resolution(self):
        with pytest.raises(OpticalResolutionError):
            compute_concentration_increment(0.5, 0.1)


class TestRoundToSignificantFigures:
    def test_rounding(self):
        assert round_to_significant_figures(12345, 4) == pytest.approx(12340)
        assert round_to_significant_figures(3.14159, 4) == pytest.approx(3.142)
        assert round_to_significant_figures(0.001234, 4) == pytest.approx(0.001234)
        assert round_to_significant_figures(0.0, 4) == 0.0


class TestComputeBaselineLinear:
    @pytest.fixture
    def linear_params(self):
        return CalibrationParams(
            model=CurveModel.LINEAR,
            coefficients=[0.1, 0.0],  # Conc = 0.1*OD
        )

    @pytest.fixture
    def clinical_range(self):
        return (2.0, 5.0)

    def test_returns_baseline_spec(self, linear_params, clinical_range):
        result = compute_baseline(0.01, linear_params, "Dog", "ALB", clinical_range)
        assert isinstance(result, BaselineSpec)

    def test_lod_from_direct_calibration(self, linear_params, clinical_range):
        result = compute_baseline(0.01, linear_params, "Dog", "ALB", clinical_range)
        assert result.lod == pytest.approx(0.001, rel=1e-3)

    def test_max_concentration_from_max_od(self, linear_params, clinical_range):
        result = compute_baseline(0.01, linear_params, "Dog", "ALB", clinical_range)
        assert result.max_concentration == pytest.approx(0.3, rel=1e-3)

    def test_reportable_range(self, linear_params, clinical_range):
        result = compute_baseline(0.01, linear_params, "Dog", "ALB", clinical_range)
        assert result.reportable_range[0] == pytest.approx(1.0, rel=1e-3)
        assert result.reportable_range[1] == pytest.approx(10.0, rel=1e-3)

    def test_effective_slope_linear(self, linear_params, clinical_range):
        result = compute_baseline(0.01, linear_params, "Dog", "ALB", clinical_range)
        assert result.minimum_slope == pytest.approx(0.1)

    def test_min_tae_percent(self, linear_params, clinical_range):
        result = compute_baseline(0.01, linear_params, "Dog", "ALB", clinical_range)
        expected_tae = (0.001 / 3.5) * 100.0
        assert result.min_tae_percent == pytest.approx(expected_tae, rel=1e-2)

    def test_no_low_slope_flag(self, linear_params, clinical_range):
        result = compute_baseline(0.01, linear_params, "Dog", "ALB", clinical_range)
        assert result.flag_low_slope is False

    def test_stores_identity_fields(self, linear_params, clinical_range):
        result = compute_baseline(0.01, linear_params, "Dog", "ALB", clinical_range)
        assert result.species == "Dog"
        assert result.analyte == "ALB"
        assert result.curve_model == CurveModel.LINEAR
        assert result.optical_resolution == 0.01


class TestLowSlopeFlag:
    def test_flag_when_slope_below_threshold(self):
        params = CalibrationParams(model=CurveModel.LINEAR, coefficients=[0.0005, 0.0])
        result = compute_baseline(0.01, params, "Dog", "ALB", (10.0, 50.0))
        assert result.flag_low_slope is True

    def test_no_flag_when_slope_above_threshold(self):
        params = CalibrationParams(model=CurveModel.LINEAR, coefficients=[0.01, 0.0])
        result = compute_baseline(0.01, params, "Dog", "ALB", (2.0, 5.0))
        assert result.flag_low_slope is False


class TestComputeBaselineNonLinear:
    def test_logarithmic_model(self):
        params = CalibrationParams(
            model=CurveModel.LOGARITHMIC,
            coefficients=[2.0, 5.0],  # Conc = 2*ln(OD) + 5
        )
        result = compute_baseline(0.01, params, "Cat", "BUN", (1.0, 10.0))
        expected_lod = 2.0 * math.log(0.01) + 5.0
        assert result.lod == pytest.approx(round_to_significant_figures(expected_lod), rel=1e-3)
        assert result.curve_model == CurveModel.LOGARITHMIC

    def test_quadratic_model(self):
        params = CalibrationParams(
            model=CurveModel.QUADRATIC,
            coefficients=[1.0, 2.0, 0.5],  # Conc = OD^2 + 2*OD + 0.5
        )
        result = compute_baseline(0.01, params, "Horse", "GLU", (5.0, 20.0))
        assert isinstance(result, BaselineSpec)
        assert result.lod > 0
        assert result.max_concentration > result.lod
        assert result.curve_model == CurveModel.QUADRATIC

    def test_logarithmic_slope_varies_with_concentration(self):
        params = CalibrationParams(
            model=CurveModel.LOGARITHMIC,
            coefficients=[2.0, 5.0],
        )
        result = compute_baseline(0.01, params, "Cat", "BUN", (1.0, 10.0))
        midpoint_od = math.exp((5.5 - 5.0) / 2.0)
        expected_slope = 2.0 / midpoint_od
        assert result.minimum_slope == pytest.approx(expected_slope, rel=1e-3)


class TestBaselineOutputRounding:
    def test_lod_rounded(self):
        params = CalibrationParams(model=CurveModel.LINEAR, coefficients=[0.03, 0.0])
        result = compute_baseline(0.01, params, "Dog", "ALB", (2.0, 5.0))
        assert result.lod == pytest.approx(0.0003, rel=1e-3)

    def test_max_concentration_rounded(self):
        params = CalibrationParams(model=CurveModel.LINEAR, coefficients=[0.03, 0.0])
        result = compute_baseline(0.01, params, "Dog", "ALB", (2.0, 5.0))
        assert result.max_concentration == pytest.approx(0.09, rel=1e-3)

    def test_reportable_range_rounded(self):
        params = CalibrationParams(model=CurveModel.LINEAR, coefficients=[0.1, 0.0])
        result = compute_baseline(0.01, params, "Dog", "ALB", (1.234567, 9.876543))
        assert result.reportable_range[0] == pytest.approx(0.6173, rel=1e-3)
        assert result.reportable_range[1] == pytest.approx(19.75, rel=1e-3)
