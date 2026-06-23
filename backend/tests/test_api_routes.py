"""Tests for API routes (baseline compute, curve-fit, curve-fit/recommend).

Requirements covered: R1, R2
"""

import pytest
from fastapi.testclient import TestClient

from backend.api.routes import app

client = TestClient(app)


# =============================================================================
# POST /api/baseline/compute Tests
# =============================================================================


class TestBaselineComputeEndpoint:
    """Tests for the baseline computation endpoint."""

    def test_valid_linear_baseline_computation(self):
        """Compute baseline with valid linear model parameters."""
        response = client.post(
            "/api/baseline/compute",
            json={
                "optical_resolution": 0.01,
                "analyte": "ALB",
                "species": "Dog",
                "calibration_slope": 0.05,
                "calibration_intercept": 0.0,
                "curve_model": "linear",
                "clinical_range_low": 2.0,
                "clinical_range_high": 5.0,
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["analyte"] == "ALB"
        assert data["species"] == "Dog"
        assert data["curve_model"] == "linear"
        assert data["optical_resolution"] == 0.01
        assert "minimum_slope" in data
        assert "lod" in data
        assert "max_concentration" in data
        assert "reportable_range" in data
        assert "min_tae_percent" in data
        assert isinstance(data["flag_low_slope"], bool)

    def test_valid_logarithmic_model(self):
        """Compute baseline with logarithmic model."""
        response = client.post(
            "/api/baseline/compute",
            json={
                "optical_resolution": 0.005,
                "analyte": "BUN",
                "species": "Cat",
                "calibration_slope": 0.3,
                "calibration_intercept": 0.1,
                "curve_model": "logarithmic",
                "clinical_range_low": 10.0,
                "clinical_range_high": 40.0,
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["analyte"] == "BUN"
        assert data["species"] == "Cat"
        assert data["curve_model"] == "logarithmic"

    def test_optical_resolution_below_minimum_rejected(self):
        """Optical resolution below 0.001 should be rejected with 422."""
        response = client.post(
            "/api/baseline/compute",
            json={
                "optical_resolution": 0.0001,
                "analyte": "ALB",
                "species": "Dog",
                "calibration_slope": 0.05,
                "calibration_intercept": 0.0,
                "curve_model": "linear",
                "clinical_range_low": 2.0,
                "clinical_range_high": 5.0,
            },
        )
        assert response.status_code == 422

    def test_optical_resolution_above_maximum_rejected(self):
        """Optical resolution above 0.1 should be rejected with 422."""
        response = client.post(
            "/api/baseline/compute",
            json={
                "optical_resolution": 0.5,
                "analyte": "ALB",
                "species": "Dog",
                "calibration_slope": 0.05,
                "calibration_intercept": 0.0,
                "curve_model": "linear",
                "clinical_range_low": 2.0,
                "clinical_range_high": 5.0,
            },
        )
        assert response.status_code == 422

    def test_invalid_species_rejected(self):
        """Invalid species value should be rejected with 422."""
        response = client.post(
            "/api/baseline/compute",
            json={
                "optical_resolution": 0.01,
                "analyte": "ALB",
                "species": "Rabbit",
                "calibration_slope": 0.05,
                "calibration_intercept": 0.0,
                "curve_model": "linear",
                "clinical_range_low": 2.0,
                "clinical_range_high": 5.0,
            },
        )
        assert response.status_code == 422

    def test_empty_analyte_rejected(self):
        """Empty analyte string should be rejected with 422."""
        response = client.post(
            "/api/baseline/compute",
            json={
                "optical_resolution": 0.01,
                "analyte": "",
                "species": "Dog",
                "calibration_slope": 0.05,
                "calibration_intercept": 0.0,
                "curve_model": "linear",
                "clinical_range_low": 2.0,
                "clinical_range_high": 5.0,
            },
        )
        assert response.status_code == 422

    def test_missing_required_fields_rejected(self):
        """Missing required fields should be rejected with 422."""
        response = client.post(
            "/api/baseline/compute",
            json={
                "optical_resolution": 0.01,
            },
        )
        assert response.status_code == 422

    def test_flag_low_slope_set_when_slope_below_threshold(self):
        """Flag should be set when minimum slope < 0.001 OD/unit."""
        # Use a very small calibration slope so the effective slope is low
        response = client.post(
            "/api/baseline/compute",
            json={
                "optical_resolution": 0.001,
                "analyte": "TEST",
                "species": "Horse",
                "calibration_slope": 0.0001,
                "calibration_intercept": 0.0,
                "curve_model": "linear",
                "clinical_range_low": 1.0,
                "clinical_range_high": 100.0,
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["flag_low_slope"] is True


# =============================================================================
# POST /api/curve-fit Tests
# =============================================================================


class TestCurveFitEndpoint:
    """Tests for the curve fitting endpoint."""

    def test_valid_curve_fit_linear_data(self):
        """Fit models to linear data - should succeed."""
        response = client.post(
            "/api/curve-fit",
            json={
                "analyte": "ALB",
                "species": "Dog",
                "concentrations": [1.0, 2.0, 3.0, 4.0, 5.0],
                "od_values": [0.1, 0.2, 0.3, 0.4, 0.5],
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert len(data) >= 1
        # Linear data should have a linear model with high R²
        linear_result = next((r for r in data if r["model"] == "linear"), None)
        assert linear_result is not None
        assert linear_result["r_squared"] > 0.99

    def test_curve_fit_returns_multiple_models(self):
        """Curve fit should return results for multiple model types."""
        response = client.post(
            "/api/curve-fit",
            json={
                "analyte": "BUN",
                "species": "Cat",
                "concentrations": [1.0, 2.0, 4.0, 8.0, 16.0],
                "od_values": [0.1, 0.2, 0.35, 0.55, 0.8],
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert len(data) >= 2  # At least linear and one non-linear

    def test_curve_fit_insufficient_data_rejected(self):
        """Fewer than 4 data points should be rejected with 422."""
        response = client.post(
            "/api/curve-fit",
            json={
                "analyte": "ALB",
                "species": "Dog",
                "concentrations": [1.0, 2.0, 3.0],
                "od_values": [0.1, 0.2, 0.3],
            },
        )
        assert response.status_code == 422

    def test_curve_fit_mismatched_lengths_rejected(self):
        """Mismatched array lengths should be rejected with 422."""
        response = client.post(
            "/api/curve-fit",
            json={
                "analyte": "ALB",
                "species": "Dog",
                "concentrations": [1.0, 2.0, 3.0, 4.0],
                "od_values": [0.1, 0.2, 0.3],
            },
        )
        assert response.status_code == 422

    def test_curve_fit_result_structure(self):
        """Each result should have model, coefficients, r_squared, residuals."""
        response = client.post(
            "/api/curve-fit",
            json={
                "analyte": "GLU",
                "species": "Horse",
                "concentrations": [1.0, 2.0, 3.0, 4.0, 5.0],
                "od_values": [0.05, 0.11, 0.16, 0.21, 0.27],
            },
        )
        assert response.status_code == 200
        data = response.json()
        for result in data:
            assert "model" in result
            assert "coefficients" in result
            assert "r_squared" in result
            assert "residuals" in result
            assert isinstance(result["coefficients"], list)
            assert isinstance(result["residuals"], list)


# =============================================================================
# POST /api/curve-fit/recommend Tests
# =============================================================================


class TestCurveFitRecommendEndpoint:
    """Tests for the curve model recommendation endpoint."""

    def test_recommend_returns_linear_for_linear_data(self):
        """Perfect linear data should recommend linear model."""
        response = client.post(
            "/api/curve-fit/recommend",
            json={
                "analyte": "ALB",
                "species": "Dog",
                "concentrations": [1.0, 2.0, 3.0, 4.0, 5.0, 6.0],
                "od_values": [0.1, 0.2, 0.3, 0.4, 0.5, 0.6],
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["recommended"] is not None
        assert data["recommended"]["model"] == "linear"
        assert data["recommended"]["r_squared"] > 0.995
        assert "all_results" in data
        assert "message" in data

    def test_recommend_includes_all_results(self):
        """Response should include all fitted model results."""
        response = client.post(
            "/api/curve-fit/recommend",
            json={
                "analyte": "BUN",
                "species": "Cat",
                "concentrations": [1.0, 2.0, 3.0, 4.0, 5.0],
                "od_values": [0.1, 0.2, 0.3, 0.4, 0.5],
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert len(data["all_results"]) >= 1

    def test_recommend_insufficient_data_rejected(self):
        """Fewer than 4 data points should be rejected with 422."""
        response = client.post(
            "/api/curve-fit/recommend",
            json={
                "analyte": "ALB",
                "species": "Dog",
                "concentrations": [1.0, 2.0],
                "od_values": [0.1, 0.2],
            },
        )
        assert response.status_code == 422

    def test_recommend_no_model_meets_threshold(self):
        """When no model achieves R² >= 0.995, recommended should be None."""
        # Use noisy data that won't fit well
        response = client.post(
            "/api/curve-fit/recommend",
            json={
                "analyte": "TEST",
                "species": "Avian",
                "concentrations": [1.0, 2.0, 3.0, 4.0, 5.0],
                "od_values": [0.5, 0.1, 0.9, 0.2, 0.8],
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["recommended"] is None
        assert "piecewise" in data["message"].lower() or "no model" in data["message"].lower()

    def test_recommend_message_included(self):
        """Response should always include a human-readable message."""
        response = client.post(
            "/api/curve-fit/recommend",
            json={
                "analyte": "ALB",
                "species": "Dog",
                "concentrations": [1.0, 2.0, 3.0, 4.0, 5.0],
                "od_values": [0.1, 0.2, 0.3, 0.4, 0.5],
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data["message"], str)
        assert len(data["message"]) > 0
