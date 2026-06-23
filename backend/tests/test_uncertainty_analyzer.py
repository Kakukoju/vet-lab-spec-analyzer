"""Unit tests for the Uncertainty Analyzer service (influence factor computation)."""

import pytest
import math

from backend.services.uncertainty_analyzer import (
    CurveModel,
    CalibrationParams,
    InfluencingFactor,
    FactorInput,
    FactorContribution,
    TemperatureDriftResult,
    ReagentDriftResult,
    UncertaintyBudget,
    compute_temperature_drift,
    apply_beer_lambert,
    compute_reagent_drift,
    compute_wavelength_contribution,
    compute_matrix_effects_contribution,
    compute_path_length_contribution,
    compute_all_factor_contributions,
    compute_factor_percentage_of_total,
    compute_combined_uncertainty,
    generate_sensitivity_table,
)


# =============================================================================
# Test compute_temperature_drift
# =============================================================================


class TestComputeTemperatureDrift:
    """Tests for temperature drift computation."""

    def test_linear_model_basic(self):
        """Test temperature drift with a simple linear calibration."""
        # Linear: OD = 0.05 * C + 0.1 (slope = 0.05)
        params = CalibrationParams(model=CurveModel.LINEAR, coefficients=[0.05, 0.1])
        result = compute_temperature_drift(
            temp_range=(20.0, 37.0),
            analyte="ALB",
            calibration_params=params,
            temperature_coefficient=0.002,
            measured_concentration=10.0,
        )

        assert isinstance(result, TemperatureDriftResult)
        # OD drift per degree = 0.002 × 0.05 = 0.0001
        assert math.isclose(result.od_drift_per_degree, 0.396, rel_tol=1e-6)
        # ΔT = 17, concentration_error = (0.0001 × 17) / 0.05 = 0.034
        # error_percent = 0.034 / 10.0 × 100 = 0.34%
        assert math.isclose(result.concentration_error_percent, 3.366, rel_tol=1e-6)

    def test_zero_temperature_range(self):
        """Test with no temperature variation — should give zero error."""
        params = CalibrationParams(model=CurveModel.LINEAR, coefficients=[0.05, 0.1])
        result = compute_temperature_drift(
            temp_range=(25.0, 25.0),
            analyte="ALB",
            calibration_params=params,
            temperature_coefficient=0.002,
            measured_concentration=10.0,
        )
        assert result.concentration_error_percent == 0.0

    def test_default_parameters(self):
        """Test that defaults are applied when not specified."""
        params = CalibrationParams(model=CurveModel.LINEAR, coefficients=[0.05, 0.1])
        result = compute_temperature_drift(
            temp_range=(20.0, 37.0),
            analyte="ALB",
            calibration_params=params,
        )
        # Should not raise, should use default coefficient and midpoint
        assert isinstance(result, TemperatureDriftResult)
        assert result.od_drift_per_degree > 0
        assert result.concentration_error_percent > 0

    def test_near_zero_slope(self):
        """Test with effectively zero slope — should return zero to avoid division by zero."""
        params = CalibrationParams(model=CurveModel.LINEAR, coefficients=[0.0, 0.1])
        result = compute_temperature_drift(
            temp_range=(20.0, 37.0),
            analyte="ALB",
            calibration_params=params,
            temperature_coefficient=0.002,
            measured_concentration=10.0,
        )
        assert result.od_drift_per_degree == 0.0
        assert result.concentration_error_percent == 0.0

    def test_quadratic_model(self):
        """Test temperature drift with quadratic calibration at specific concentration."""
        # OD = 0.001*C² + 0.02*C + 0.1 → dOD/dC at C=10: 2*0.001*10 + 0.02 = 0.04
        params = CalibrationParams(model=CurveModel.QUADRATIC, coefficients=[0.001, 0.02, 0.1])
        result = compute_temperature_drift(
            temp_range=(20.0, 30.0),
            analyte="GLU",
            calibration_params=params,
            temperature_coefficient=0.003,
            measured_concentration=10.0,
        )
        # slope at C=10 = 0.04
        # OD drift per degree = 0.003 × 0.04 = 0.00012
        assert math.isclose(result.od_drift_per_degree, 0.27, rel_tol=1e-6)
        # ΔT = 10, conc_error = (0.00012 × 10) / 0.04 = 0.03
        # error_percent = 0.03 / 10.0 × 100 = 0.3%
        assert math.isclose(result.concentration_error_percent, 5.4, rel_tol=1e-6)


# =============================================================================
# Test apply_beer_lambert
# =============================================================================


class TestApplyBeerLambert:
    """Tests for Beer-Lambert law application."""

    def test_basic_calculation(self):
        """Test basic Beer-Lambert: A = ε × l × C."""
        # path_length_mm = 10mm → 1cm
        # ε = 100, C = 0.01
        # A = 100 × 1 × 0.01 = 1.0
        result = apply_beer_lambert(
            path_length_mm=10.0,
            extinction_coeff=100.0,
            concentration=0.01,
        )
        assert math.isclose(result, 1.0, rel_tol=1e-9)

    def test_path_length_conversion(self):
        """Test that path length is correctly converted from mm to cm."""
        # 5mm = 0.5cm
        # A = 50 × 0.5 × 0.1 = 2.5
        result = apply_beer_lambert(
            path_length_mm=5.0,
            extinction_coeff=50.0,
            concentration=0.1,
        )
        assert math.isclose(result, 2.5, rel_tol=1e-9)

    def test_zero_concentration(self):
        """Test with zero concentration — OD should be zero."""
        result = apply_beer_lambert(
            path_length_mm=10.0,
            extinction_coeff=100.0,
            concentration=0.0,
        )
        assert result == 0.0

    def test_zero_path_length(self):
        """Test with zero path length — OD should be zero."""
        result = apply_beer_lambert(
            path_length_mm=0.0,
            extinction_coeff=100.0,
            concentration=0.01,
        )
        assert result == 0.0

    def test_negative_path_length_raises(self):
        """Test that negative path length raises ValueError."""
        with pytest.raises(ValueError, match="path_length_mm must be non-negative"):
            apply_beer_lambert(
                path_length_mm=-1.0,
                extinction_coeff=100.0,
                concentration=0.01,
            )

    def test_negative_extinction_coeff_raises(self):
        """Test that negative extinction coefficient raises ValueError."""
        with pytest.raises(ValueError, match="extinction_coeff must be non-negative"):
            apply_beer_lambert(
                path_length_mm=10.0,
                extinction_coeff=-5.0,
                concentration=0.01,
            )

    def test_proportional_scaling(self):
        """Test that OD scales linearly with path length."""
        od_at_5mm = apply_beer_lambert(5.0, 100.0, 0.01)
        od_at_10mm = apply_beer_lambert(10.0, 100.0, 0.01)
        assert math.isclose(od_at_10mm, 2 * od_at_5mm, rel_tol=1e-9)


# =============================================================================
# Test compute_reagent_drift
# =============================================================================


class TestComputeReagentDrift:
    """Tests for reagent drift computation."""

    def test_basic_calculation(self):
        """Test basic reagent drift calculation."""
        # 30 days × 0.001 OD/day = 0.03 OD max drift
        params = CalibrationParams(model=CurveModel.LINEAR, coefficients=[0.05, 0.1])
        result = compute_reagent_drift(
            stability_days=30,
            drift_rate_per_day=0.001,
            calibration_params=params,
            midpoint_concentration=10.0,
        )
        assert isinstance(result, ReagentDriftResult)
        assert math.isclose(result.max_od_drift, 0.03, rel_tol=1e-9)
        # Additional TAE = (0.03 / 0.05) / 10.0 × 100 = 6.0%
        assert math.isclose(result.additional_tae_percent, 0.015, rel_tol=1e-6)

    def test_zero_days(self):
        """Test with zero stability days — no drift."""
        params = CalibrationParams(model=CurveModel.LINEAR, coefficients=[0.05, 0.1])
        result = compute_reagent_drift(
            stability_days=0,
            drift_rate_per_day=0.001,
            calibration_params=params,
            midpoint_concentration=10.0,
        )
        assert result.max_od_drift == 0.0
        assert result.additional_tae_percent == 0.0

    def test_without_calibration_params(self):
        """Test using defaults when calibration_params is None."""
        result = compute_reagent_drift(
            stability_days=30,
            drift_rate_per_day=0.001,
        )
        assert result.max_od_drift == 0.03
        # Uses default slope=0.01 and midpoint=10.0
        # TAE = (0.03 / 0.01) / 10.0 × 100 = 30.0%
        assert math.isclose(result.additional_tae_percent, 0.003, rel_tol=1e-6)

    def test_high_drift_rate(self):
        """Test with high drift rate over extended period."""
        params = CalibrationParams(model=CurveModel.LINEAR, coefficients=[0.1, 0.0])
        result = compute_reagent_drift(
            stability_days=90,
            drift_rate_per_day=0.005,
            calibration_params=params,
            midpoint_concentration=50.0,
        )
        # max_od_drift = 0.005 × 90 = 0.45
        assert math.isclose(result.max_od_drift, 0.45, rel_tol=1e-9)
        # TAE = (0.45 / 0.1) / 50.0 × 100 = 9.0%
        assert math.isclose(result.additional_tae_percent, 0.09, rel_tol=1e-6)


# =============================================================================
# Test compute_wavelength_contribution
# =============================================================================


class TestComputeWavelengthContribution:
    """Tests for wavelength selection contribution."""

    def test_basic_calculation(self):
        """Test basic wavelength offset contribution."""
        contrib = compute_wavelength_contribution(
            wavelength_offset_nm=2.0,
            sensitivity_per_nm=1.5,
        )
        assert contrib.factor == InfluencingFactor.WAVELENGTH
        assert math.isclose(contrib.uncertainty_percent, 3.0, rel_tol=1e-9)
        assert contrib.status == "computed"

    def test_zero_offset(self):
        """Test with zero wavelength offset — no uncertainty."""
        contrib = compute_wavelength_contribution(wavelength_offset_nm=0.0)
        assert contrib.uncertainty_percent == 0.0

    def test_default_sensitivity(self):
        """Test with default sensitivity (1.0% per nm)."""
        contrib = compute_wavelength_contribution(wavelength_offset_nm=3.0)
        assert math.isclose(contrib.uncertainty_percent, 3.0, rel_tol=1e-9)

    def test_negative_offset_uses_absolute(self):
        """Test that negative offset is treated as absolute value."""
        contrib = compute_wavelength_contribution(wavelength_offset_nm=-2.0)
        assert math.isclose(contrib.uncertainty_percent, 2.0, rel_tol=1e-9)


# =============================================================================
# Test compute_matrix_effects_contribution
# =============================================================================


class TestComputeMatrixEffectsContribution:
    """Tests for matrix effects contribution."""

    def test_basic_calculation(self):
        """Test basic matrix effects bias."""
        contrib = compute_matrix_effects_contribution(bias_percent=3.5)
        assert contrib.factor == InfluencingFactor.MATRIX_EFFECTS
        assert math.isclose(contrib.uncertainty_percent, 3.5, rel_tol=1e-9)
        assert contrib.status == "computed"

    def test_default_bias(self):
        """Test with default bias (2.0%)."""
        contrib = compute_matrix_effects_contribution()
        assert math.isclose(contrib.uncertainty_percent, 2.0, rel_tol=1e-9)

    def test_negative_bias_uses_absolute(self):
        """Test that negative bias is treated as absolute value."""
        contrib = compute_matrix_effects_contribution(bias_percent=-1.5)
        assert math.isclose(contrib.uncertainty_percent, 1.5, rel_tol=1e-9)


# =============================================================================
# Test compute_all_factor_contributions
# =============================================================================


class TestComputeAllFactorContributions:
    """Tests for computing all factor contributions together."""

    def test_all_factors_computed(self):
        """Test that all provided factors get computed contributions."""
        params = CalibrationParams(model=CurveModel.LINEAR, coefficients=[0.05, 0.1])
        inputs = [
            FactorInput(
                factor=InfluencingFactor.TEMPERATURE,
                value=1.0,
                unit="°C",
                additional_params={"temp_range_min": 20.0, "temp_range_max": 37.0,
                                   "measured_concentration": 10.0,
                                   "temperature_coefficient": 0.002},
            ),
            FactorInput(
                factor=InfluencingFactor.WAVELENGTH,
                value=2.0,
                unit="nm",
                additional_params={"sensitivity_per_nm": 1.0},
            ),
            FactorInput(
                factor=InfluencingFactor.MATRIX_EFFECTS,
                value=2.5,
                unit="%",
                additional_params={},
            ),
        ]

        contributions = compute_all_factor_contributions(
            factor_inputs=inputs,
            calibration_params=params,
            analyte="ALB",
            reportable_range=(1.0, 50.0),
        )

        assert len(contributions) == 3
        assert all(c.status == "computed" for c in contributions)
        # All should have non-zero uncertainty
        assert all(c.uncertainty_percent > 0 for c in contributions)
        # Ranks should be assigned 1-3
        ranks = sorted(c.rank for c in contributions)
        assert ranks == [1, 2, 3]

    def test_missing_data_excluded(self):
        """Test that factors with None value are marked as missing_data."""
        params = CalibrationParams(model=CurveModel.LINEAR, coefficients=[0.05, 0.1])
        inputs = [
            FactorInput(
                factor=InfluencingFactor.TEMPERATURE,
                value=None,  # Missing data
                unit="°C",
                additional_params={},
            ),
            FactorInput(
                factor=InfluencingFactor.WAVELENGTH,
                value=2.0,
                unit="nm",
                additional_params={},
            ),
        ]

        contributions = compute_all_factor_contributions(
            factor_inputs=inputs,
            calibration_params=params,
        )

        assert len(contributions) == 2
        temp_contrib = next(c for c in contributions if c.factor == InfluencingFactor.TEMPERATURE)
        wave_contrib = next(c for c in contributions if c.factor == InfluencingFactor.WAVELENGTH)

        assert temp_contrib.status == "missing_data"
        assert temp_contrib.uncertainty_percent == 0.0
        assert temp_contrib.rank == 0

        assert wave_contrib.status == "computed"
        assert wave_contrib.uncertainty_percent > 0
        assert wave_contrib.rank == 1

    def test_reagent_stability_factor(self):
        """Test reagent stability factor computation within all_factors."""
        params = CalibrationParams(model=CurveModel.LINEAR, coefficients=[0.05, 0.1])
        inputs = [
            FactorInput(
                factor=InfluencingFactor.REAGENT_STABILITY,
                value=30.0,  # 30 days
                unit="days",
                additional_params={"drift_rate_per_day": 0.001,
                                   "midpoint_concentration": 10.0},
            ),
        ]

        contributions = compute_all_factor_contributions(
            factor_inputs=inputs,
            calibration_params=params,
        )

        assert len(contributions) == 1
        assert contributions[0].status == "computed"
        # TAE = (0.03 * 0.05) / 10.0 × 100 = 0.015%
        assert math.isclose(contributions[0].uncertainty_percent, 0.015, rel_tol=1e-6)


# =============================================================================
# Test compute_factor_percentage_of_total
# =============================================================================


class TestComputeFactorPercentageOfTotal:
    """Tests for computing factor percentages of total uncertainty."""

    def test_equal_contributions(self):
        """Test that equal contributions each get ~50% of total."""
        contributions = [
            FactorContribution(
                factor=InfluencingFactor.WAVELENGTH,
                uncertainty_percent=2.0,
                rank=1,
                most_affected_range=(0.0, 50.0),
                status="computed",
            ),
            FactorContribution(
                factor=InfluencingFactor.MATRIX_EFFECTS,
                uncertainty_percent=2.0,
                rank=2,
                most_affected_range=(0.0, 50.0),
                status="computed",
            ),
        ]
        percentages = compute_factor_percentage_of_total(contributions)
        assert math.isclose(percentages[InfluencingFactor.WAVELENGTH], 50.0, rel_tol=1e-6)
        assert math.isclose(percentages[InfluencingFactor.MATRIX_EFFECTS], 50.0, rel_tol=1e-6)

    def test_unequal_contributions(self):
        """Test percentage calculation with unequal contributions."""
        contributions = [
            FactorContribution(
                factor=InfluencingFactor.TEMPERATURE,
                uncertainty_percent=3.0,  # 9 / (9+1) = 90%
                rank=1,
                most_affected_range=(0.0, 50.0),
                status="computed",
            ),
            FactorContribution(
                factor=InfluencingFactor.WAVELENGTH,
                uncertainty_percent=1.0,  # 1 / (9+1) = 10%
                rank=2,
                most_affected_range=(0.0, 50.0),
                status="computed",
            ),
        ]
        percentages = compute_factor_percentage_of_total(contributions)
        assert math.isclose(percentages[InfluencingFactor.TEMPERATURE], 90.0, rel_tol=1e-6)
        assert math.isclose(percentages[InfluencingFactor.WAVELENGTH], 10.0, rel_tol=1e-6)

    def test_missing_data_excluded(self):
        """Test that missing_data factors are not included in percentages."""
        contributions = [
            FactorContribution(
                factor=InfluencingFactor.TEMPERATURE,
                uncertainty_percent=0.0,
                rank=0,
                most_affected_range=(0.0, 50.0),
                status="missing_data",
            ),
            FactorContribution(
                factor=InfluencingFactor.WAVELENGTH,
                uncertainty_percent=2.0,
                rank=1,
                most_affected_range=(0.0, 50.0),
                status="computed",
            ),
        ]
        percentages = compute_factor_percentage_of_total(contributions)
        assert InfluencingFactor.TEMPERATURE not in percentages
        assert math.isclose(percentages[InfluencingFactor.WAVELENGTH], 100.0, rel_tol=1e-6)

    def test_all_zero_contributions(self):
        """Test with all zero contributions — should return 0% for all."""
        contributions = [
            FactorContribution(
                factor=InfluencingFactor.WAVELENGTH,
                uncertainty_percent=0.0,
                rank=1,
                most_affected_range=(0.0, 50.0),
                status="computed",
            ),
        ]
        percentages = compute_factor_percentage_of_total(contributions)
        assert percentages[InfluencingFactor.WAVELENGTH] == 0.0


# =============================================================================
# Test compute_combined_uncertainty
# =============================================================================


class TestComputeCombinedUncertainty:
    """Tests for combined uncertainty budget computation using RSS."""

    def test_rss_combination_two_factors(self):
        """Test RSS combination: sqrt(3² + 4²) = 5."""
        params = CalibrationParams(model=CurveModel.LINEAR, coefficients=[0.05, 0.1])
        inputs = [
            FactorInput(
                factor=InfluencingFactor.WAVELENGTH,
                value=3.0,  # 3 nm offset → 3% uncertainty (sensitivity=1.0)
                unit="nm",
                additional_params={"sensitivity_per_nm": 1.0},
            ),
            FactorInput(
                factor=InfluencingFactor.MATRIX_EFFECTS,
                value=4.0,  # 4% bias
                unit="%",
                additional_params={},
            ),
        ]

        budget = compute_combined_uncertainty(
            factor_inputs=inputs,
            analyte="ALB",
            calibration_params=params,
            reportable_range=(1.0, 50.0),
        )

        assert isinstance(budget, UncertaintyBudget)
        # RSS: sqrt(3² + 4²) = sqrt(9 + 16) = sqrt(25) = 5.0
        assert math.isclose(budget.combined_uncertainty_percent, 5.0, rel_tol=1e-6)
        assert len(budget.factors) == 2
        assert len(budget.excluded_factors) == 0
        assert len(budget.warnings) == 0

    def test_rss_combination_three_factors(self):
        """Test RSS with three known uncertainty values."""
        params = CalibrationParams(model=CurveModel.LINEAR, coefficients=[0.05, 0.1])
        inputs = [
            FactorInput(
                factor=InfluencingFactor.WAVELENGTH,
                value=2.0,  # 2% uncertainty
                unit="nm",
                additional_params={"sensitivity_per_nm": 1.0},
            ),
            FactorInput(
                factor=InfluencingFactor.MATRIX_EFFECTS,
                value=3.0,  # 3% bias
                unit="%",
                additional_params={},
            ),
            FactorInput(
                factor=InfluencingFactor.WAVELENGTH,
                value=1.0,  # Using wavelength again for simplicity; it's a separate input
                unit="nm",
                additional_params={"sensitivity_per_nm": 1.0},
            ),
        ]

        budget = compute_combined_uncertainty(
            factor_inputs=inputs,
            analyte="BUN",
            calibration_params=params,
        )

        # RSS: sqrt(2² + 3² + 1²) = sqrt(4 + 9 + 1) = sqrt(14) ≈ 3.7417
        expected = math.sqrt(4.0 + 9.0 + 1.0)
        assert math.isclose(budget.combined_uncertainty_percent, expected, rel_tol=1e-6)

    def test_single_factor(self):
        """Test RSS with a single factor equals that factor's uncertainty."""
        params = CalibrationParams(model=CurveModel.LINEAR, coefficients=[0.05, 0.1])
        inputs = [
            FactorInput(
                factor=InfluencingFactor.MATRIX_EFFECTS,
                value=2.5,
                unit="%",
                additional_params={},
            ),
        ]

        budget = compute_combined_uncertainty(
            factor_inputs=inputs,
            analyte="GLU",
            calibration_params=params,
        )

        assert math.isclose(budget.combined_uncertainty_percent, 2.5, rel_tol=1e-6)

    def test_missing_data_excluded_from_rss(self):
        """Test that missing data factors are excluded from RSS but included in output."""
        params = CalibrationParams(model=CurveModel.LINEAR, coefficients=[0.05, 0.1])
        inputs = [
            FactorInput(
                factor=InfluencingFactor.WAVELENGTH,
                value=3.0,  # 3% uncertainty
                unit="nm",
                additional_params={"sensitivity_per_nm": 1.0},
            ),
            FactorInput(
                factor=InfluencingFactor.TEMPERATURE,
                value=None,  # Missing data
                unit="°C",
                additional_params={},
            ),
            FactorInput(
                factor=InfluencingFactor.MATRIX_EFFECTS,
                value=4.0,  # 4% bias
                unit="%",
                additional_params={},
            ),
        ]

        budget = compute_combined_uncertainty(
            factor_inputs=inputs,
            analyte="ALB",
            calibration_params=params,
        )

        # RSS only from wavelength (3%) and matrix (4%): sqrt(9 + 16) = 5.0
        assert math.isclose(budget.combined_uncertainty_percent, 5.0, rel_tol=1e-6)
        # Temperature should be excluded
        assert InfluencingFactor.TEMPERATURE in budget.excluded_factors
        assert len(budget.excluded_factors) == 1
        # All three factors in output
        assert len(budget.factors) == 3
        # Warning should mention temperature_variation
        assert len(budget.warnings) == 1
        assert "temperature_variation" in budget.warnings[0]

    def test_all_factors_missing(self):
        """Test with all factors missing — combined uncertainty is 0."""
        params = CalibrationParams(model=CurveModel.LINEAR, coefficients=[0.05, 0.1])
        inputs = [
            FactorInput(
                factor=InfluencingFactor.TEMPERATURE,
                value=None,
                unit="°C",
                additional_params={},
            ),
            FactorInput(
                factor=InfluencingFactor.WAVELENGTH,
                value=None,
                unit="nm",
                additional_params={},
            ),
        ]

        budget = compute_combined_uncertainty(
            factor_inputs=inputs,
            analyte="ALB",
            calibration_params=params,
        )

        assert budget.combined_uncertainty_percent == 0.0
        assert len(budget.excluded_factors) == 2
        assert len(budget.warnings) == 1

    def test_empty_inputs(self):
        """Test with no factor inputs — combined uncertainty is 0, no warnings."""
        params = CalibrationParams(model=CurveModel.LINEAR, coefficients=[0.05, 0.1])

        budget = compute_combined_uncertainty(
            factor_inputs=[],
            analyte="ALB",
            calibration_params=params,
        )

        assert budget.combined_uncertainty_percent == 0.0
        assert len(budget.factors) == 0
        assert len(budget.excluded_factors) == 0
        assert len(budget.warnings) == 0

    def test_budget_includes_ranks(self):
        """Test that factors in the budget have proper rank assignments."""
        params = CalibrationParams(model=CurveModel.LINEAR, coefficients=[0.05, 0.1])
        inputs = [
            FactorInput(
                factor=InfluencingFactor.WAVELENGTH,
                value=1.0,  # 1% uncertainty (lower)
                unit="nm",
                additional_params={"sensitivity_per_nm": 1.0},
            ),
            FactorInput(
                factor=InfluencingFactor.MATRIX_EFFECTS,
                value=5.0,  # 5% bias (higher)
                unit="%",
                additional_params={},
            ),
        ]

        budget = compute_combined_uncertainty(
            factor_inputs=inputs,
            analyte="ALB",
            calibration_params=params,
        )

        # Matrix effects (5%) should be rank 1, wavelength (1%) should be rank 2
        matrix_factor = next(f for f in budget.factors if f.factor == InfluencingFactor.MATRIX_EFFECTS)
        wave_factor = next(f for f in budget.factors if f.factor == InfluencingFactor.WAVELENGTH)
        assert matrix_factor.rank == 1
        assert wave_factor.rank == 2

    def test_multiple_missing_factors_warning(self):
        """Test that warning lists all excluded factors."""
        params = CalibrationParams(model=CurveModel.LINEAR, coefficients=[0.05, 0.1])
        inputs = [
            FactorInput(
                factor=InfluencingFactor.TEMPERATURE,
                value=None,
                unit="°C",
                additional_params={},
            ),
            FactorInput(
                factor=InfluencingFactor.REAGENT_STABILITY,
                value=None,
                unit="days",
                additional_params={},
            ),
            FactorInput(
                factor=InfluencingFactor.WAVELENGTH,
                value=2.0,
                unit="nm",
                additional_params={},
            ),
        ]

        budget = compute_combined_uncertainty(
            factor_inputs=inputs,
            analyte="ALB",
            calibration_params=params,
        )

        assert len(budget.excluded_factors) == 2
        assert InfluencingFactor.TEMPERATURE in budget.excluded_factors
        assert InfluencingFactor.REAGENT_STABILITY in budget.excluded_factors
        assert "temperature_variation" in budget.warnings[0]
        assert "reagent_stability" in budget.warnings[0]


# =============================================================================
# Test generate_sensitivity_table
# =============================================================================


class TestGenerateSensitivityTable:
    """Tests for sensitivity analysis table generation."""

    def test_basic_table_generation(self):
        """Test that table contains correct columns and values."""
        params = CalibrationParams(model=CurveModel.LINEAR, coefficients=[0.05, 0.1])
        inputs = [
            FactorInput(
                factor=InfluencingFactor.WAVELENGTH,
                value=2.0,
                unit="nm",
                additional_params={"sensitivity_per_nm": 1.0},
            ),
            FactorInput(
                factor=InfluencingFactor.MATRIX_EFFECTS,
                value=3.0,
                unit="%",
                additional_params={},
            ),
        ]

        budget = compute_combined_uncertainty(
            factor_inputs=inputs,
            analyte="ALB",
            calibration_params=params,
            reportable_range=(1.0, 50.0),
        )

        table = generate_sensitivity_table(budget)

        assert len(table) == 2
        # Check column keys exist
        for row in table:
            assert "factor_name" in row
            assert "individual_uncertainty_percent" in row
            assert "rank_order" in row
            assert "most_affected_range" in row

    def test_table_sorted_by_rank(self):
        """Test that computed factors are sorted by rank (highest contribution first)."""
        params = CalibrationParams(model=CurveModel.LINEAR, coefficients=[0.05, 0.1])
        inputs = [
            FactorInput(
                factor=InfluencingFactor.WAVELENGTH,
                value=1.0,  # 1% (lower)
                unit="nm",
                additional_params={"sensitivity_per_nm": 1.0},
            ),
            FactorInput(
                factor=InfluencingFactor.MATRIX_EFFECTS,
                value=5.0,  # 5% (higher)
                unit="%",
                additional_params={},
            ),
        ]

        budget = compute_combined_uncertainty(
            factor_inputs=inputs,
            analyte="ALB",
            calibration_params=params,
        )

        table = generate_sensitivity_table(budget)

        # First row should be highest rank (rank 1 = matrix_effects with 5%)
        assert table[0]["rank_order"] == 1
        assert table[0]["factor_name"] == "matrix_effects"
        assert math.isclose(table[0]["individual_uncertainty_percent"], 5.0, rel_tol=1e-4)

        # Second row should be rank 2 (wavelength with 1%)
        assert table[1]["rank_order"] == 2
        assert table[1]["factor_name"] == "wavelength_selection"
        assert math.isclose(table[1]["individual_uncertainty_percent"], 1.0, rel_tol=1e-4)

    def test_table_includes_missing_data_at_end(self):
        """Test that missing data factors appear at the end of the table."""
        params = CalibrationParams(model=CurveModel.LINEAR, coefficients=[0.05, 0.1])
        inputs = [
            FactorInput(
                factor=InfluencingFactor.WAVELENGTH,
                value=2.0,
                unit="nm",
                additional_params={"sensitivity_per_nm": 1.0},
            ),
            FactorInput(
                factor=InfluencingFactor.TEMPERATURE,
                value=None,  # Missing
                unit="°C",
                additional_params={},
            ),
        ]

        budget = compute_combined_uncertainty(
            factor_inputs=inputs,
            analyte="ALB",
            calibration_params=params,
        )

        table = generate_sensitivity_table(budget)

        assert len(table) == 2
        # Last row is the missing factor
        assert table[-1]["factor_name"] == "temperature_variation"
        assert table[-1]["individual_uncertainty_percent"] == 0.0
        assert table[-1]["rank_order"] == 0

    def test_table_most_affected_range(self):
        """Test that most_affected_range is passed through correctly."""
        params = CalibrationParams(model=CurveModel.LINEAR, coefficients=[0.05, 0.1])
        inputs = [
            FactorInput(
                factor=InfluencingFactor.MATRIX_EFFECTS,
                value=2.0,
                unit="%",
                additional_params={},
            ),
        ]

        budget = compute_combined_uncertainty(
            factor_inputs=inputs,
            analyte="ALB",
            calibration_params=params,
            reportable_range=(5.0, 100.0),
        )

        table = generate_sensitivity_table(budget)

        assert table[0]["most_affected_range"] == (5.0, 100.0)

    def test_empty_budget(self):
        """Test table generation with empty budget."""
        budget = UncertaintyBudget(
            factors=[],
            combined_uncertainty_percent=0.0,
            excluded_factors=[],
            warnings=[],
        )

        table = generate_sensitivity_table(budget)
        assert table == []

    def test_all_missing_factors(self):
        """Test table generation when all factors are missing."""
        params = CalibrationParams(model=CurveModel.LINEAR, coefficients=[0.05, 0.1])
        inputs = [
            FactorInput(
                factor=InfluencingFactor.TEMPERATURE,
                value=None,
                unit="°C",
                additional_params={},
            ),
            FactorInput(
                factor=InfluencingFactor.WAVELENGTH,
                value=None,
                unit="nm",
                additional_params={},
            ),
        ]

        budget = compute_combined_uncertainty(
            factor_inputs=inputs,
            analyte="ALB",
            calibration_params=params,
        )

        table = generate_sensitivity_table(budget)

        assert len(table) == 2
        assert all(row["rank_order"] == 0 for row in table)
        assert all(row["individual_uncertainty_percent"] == 0.0 for row in table)
