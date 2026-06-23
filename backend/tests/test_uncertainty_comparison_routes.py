"""Tests for uncertainty, comparison, and export API endpoints.

Requirements covered: R3, R5.5, R7.4
"""

import pytest
from fastapi.testclient import TestClient

from backend.api.routes import app

client = TestClient(app)


# =============================================================================
# POST /api/uncertainty/compute Tests
# =============================================================================


class TestUncertaintyCompute:
    """Tests for the POST /api/uncertainty/compute endpoint."""

    def test_compute_with_valid_factors(self):
        """Should return combined uncertainty budget with valid factors."""
        response = client.post("/api/uncertainty/compute", json={
            "analyte": "ALB",
            "species": "Dog",
            "factors": [
                {"factor": "wavelength_selection", "value": 2.0, "unit": "nm"},
                {
                    "factor": "temperature_variation",
                    "value": 1.0,
                    "unit": "C",
                    "additional_params": {"temp_range_min": 20.0, "temp_range_max": 37.0},
                },
            ],
            "calibration_params": {"model": "linear", "coefficients": [0.05, 0.1]},
        })
        assert response.status_code == 200
        data = response.json()
        assert "combined_uncertainty_percent" in data
        assert data["combined_uncertainty_percent"] > 0
        assert len(data["factors"]) == 2
        assert data["analyte"] == "ALB"
        assert data["species"] == "Dog"
        assert "sensitivity_table" in data

    def test_compute_with_missing_data_factor(self):
        """Should handle factors with None value (missing data)."""
        response = client.post("/api/uncertainty/compute", json={
            "analyte": "BUN",
            "species": "Cat",
            "factors": [
                {"factor": "wavelength_selection", "value": None, "unit": "nm"},
                {"factor": "matrix_effects", "value": 3.0, "unit": "%"},
            ],
            "calibration_params": {"model": "linear", "coefficients": [0.02, 0.05]},
        })
        assert response.status_code == 200
        data = response.json()
        assert len(data["excluded_factors"]) == 1
        assert "wavelength_selection" in data["excluded_factors"]
        assert len(data["warnings"]) > 0

    def test_compute_with_invalid_factor_name(self):
        """Should reject invalid factor enum values."""
        response = client.post("/api/uncertainty/compute", json={
            "analyte": "ALB",
            "species": "Dog",
            "factors": [
                {"factor": "nonexistent_factor", "value": 1.0, "unit": "nm"},
            ],
            "calibration_params": {"model": "linear", "coefficients": [0.05, 0.1]},
        })
        assert response.status_code == 422

    def test_compute_with_invalid_curve_model(self):
        """Should reject invalid curve model."""
        response = client.post("/api/uncertainty/compute", json={
            "analyte": "ALB",
            "species": "Dog",
            "factors": [
                {"factor": "wavelength_selection", "value": 1.0, "unit": "nm"},
            ],
            "calibration_params": {"model": "cubic", "coefficients": [0.1, 0.2]},
        })
        assert response.status_code == 422

    def test_compute_with_all_five_factors(self):
        """Should compute budget with all five influencing factors."""
        response = client.post("/api/uncertainty/compute", json={
            "analyte": "GLU",
            "species": "Horse",
            "factors": [
                {"factor": "wavelength_selection", "value": 1.5, "unit": "nm"},
                {"factor": "optical_path_length", "value": 10.0, "unit": "mm",
                 "additional_params": {"extinction_coeff": 0.5, "concentration": 5.0}},
                {"factor": "temperature_variation", "value": 1.0, "unit": "C",
                 "additional_params": {"temp_range_min": 22.0, "temp_range_max": 37.0}},
                {"factor": "reagent_stability", "value": 30.0, "unit": "days",
                 "additional_params": {"drift_rate_per_day": 0.001}},
                {"factor": "matrix_effects", "value": 2.5, "unit": "%"},
            ],
            "calibration_params": {"model": "linear", "coefficients": [0.04, 0.02]},
        })
        assert response.status_code == 200
        data = response.json()
        assert data["combined_uncertainty_percent"] > 0
        assert len(data["factors"]) == 5
        assert all(f["status"] == "computed" for f in data["factors"])
        assert data["excluded_factors"] == []

    def test_compute_with_empty_analyte_rejected(self):
        """Should reject empty analyte name."""
        response = client.post("/api/uncertainty/compute", json={
            "analyte": "",
            "species": "Dog",
            "factors": [{"factor": "wavelength_selection", "value": 1.0, "unit": "nm"}],
            "calibration_params": {"model": "linear", "coefficients": [0.05, 0.1]},
        })
        assert response.status_code == 422


# =============================================================================
# POST /api/comparison/compare Tests
# =============================================================================


class TestComparisonCompare:
    """Tests for the POST /api/comparison/compare endpoint."""

    def test_compare_with_too_few_models(self):
        """Should reject comparison with fewer than 2 model IDs."""
        response = client.post("/api/comparison/compare", json={
            "model_ids": [1],
        })
        assert response.status_code == 422

    def test_compare_with_too_many_models(self):
        """Should reject comparison with more than 10 model IDs."""
        response = client.post("/api/comparison/compare", json={
            "model_ids": list(range(1, 12)),  # 11 IDs
        })
        assert response.status_code == 422

    def test_compare_with_nonexistent_models(self):
        """Should return 400 for non-existent model IDs."""
        response = client.post("/api/comparison/compare", json={
            "model_ids": [9999, 9998],
        })
        assert response.status_code == 400

    def test_compare_with_optional_filters(self):
        """Should accept optional species and analyte filters."""
        response = client.post("/api/comparison/compare", json={
            "model_ids": [9999, 9998],
            "species": "Dog",
            "analytes": ["ALB", "BUN"],
            "include_baseline": False,
        })
        # Should get 400 (non-existent models), not 422 (validation)
        assert response.status_code == 400


# =============================================================================
# POST /api/export/{format} Tests
# =============================================================================


class TestExportEndpoint:
    """Tests for the POST /api/export/{format} endpoint."""

    def test_export_invalid_format_path(self):
        """Should reject invalid format in path parameter."""
        response = client.post("/api/export/xml", json={
            "model_ids": [1, 2],
            "format": "csv",
            "include_citations": True,
            "include_uncertainty_notes": True,
            "include_computation_params": True,
        })
        assert response.status_code == 422

    def test_export_with_nonexistent_models(self):
        """Should return 400 for non-existent model IDs."""
        response = client.post("/api/export/csv", json={
            "model_ids": [9999, 9998],
            "format": "csv",
            "include_citations": True,
            "include_uncertainty_notes": True,
            "include_computation_params": True,
        })
        assert response.status_code == 400

    def test_export_validates_model_count(self):
        """Should reject fewer than 2 model IDs."""
        response = client.post("/api/export/csv", json={
            "model_ids": [1],
            "format": "csv",
            "include_citations": True,
            "include_uncertainty_notes": True,
            "include_computation_params": True,
        })
        assert response.status_code == 422

    def test_export_validates_format_field(self):
        """Should reject invalid format in request body."""
        response = client.post("/api/export/csv", json={
            "model_ids": [1, 2],
            "format": "xlsx",
            "include_citations": True,
            "include_uncertainty_notes": True,
            "include_computation_params": True,
        })
        assert response.status_code == 422
