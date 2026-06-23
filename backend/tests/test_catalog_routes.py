"""Tests for catalog and filter API endpoints.

Requirements covered: R4, R5.1, R5.2, R5.3, R6, R8
"""

import pytest
from fastapi.testclient import TestClient

from backend.api.routes import app

client = TestClient(app)


# =============================================================================
# GET /api/catalog/analyzers Tests
# =============================================================================


class TestGetAnalyzers:
    """Tests for the GET /api/catalog/analyzers endpoint."""

    def test_get_analyzers_returns_list(self):
        """GET /api/catalog/analyzers should return a list."""
        response = client.get("/api/catalog/analyzers")
        assert response.status_code == 200
        assert isinstance(response.json(), list)


# =============================================================================
# POST /api/catalog/analyzers Tests
# =============================================================================


class TestCreateAnalyzerSpec:
    """Tests for the POST /api/catalog/analyzers endpoint."""

    def test_create_valid_analyzer_spec(self):
        """Create analyzer spec with valid data returns 201."""
        response = client.post(
            "/api/catalog/analyzers",
            json={
                "manufacturer": "IDEXX",
                "model_name": "Catalyst One",
                "category": "biochemistry",
                "wavelength_nm": 340.0,
                "resolution_od": 0.01,
                "path_length_mm": 10.0,
                "publication_date": "2023-01-15",
                "analyte_specs": [
                    {
                        "analyte_name": "ALB",
                        "species": "Dog",
                        "tae_percent": 12.5,
                        "lod": 0.5,
                        "reportable_range_low": 1.0,
                        "reportable_range_high": 8.0,
                        "data_source": "manufacturer",
                    }
                ],
            },
        )
        assert response.status_code == 201
        data = response.json()
        assert data["manufacturer"] == "IDEXX"
        assert data["model_name"] == "Catalyst One"
        assert data["category"] == "biochemistry"
        assert len(data["analyte_specs"]) == 1
        assert data["analyte_specs"][0]["analyte_name"] == "ALB"
        assert data["analyte_specs"][0]["tae_percent"] == 12.5

    def test_create_analyzer_spec_empty_analytes_rejected(self):
        """Analyzer spec with no analyte specs should be rejected with 422."""
        response = client.post(
            "/api/catalog/analyzers",
            json={
                "manufacturer": "IDEXX",
                "model_name": "Test",
                "category": "biochemistry",
                "wavelength_nm": 340.0,
                "resolution_od": 0.01,
                "path_length_mm": 10.0,
                "publication_date": "2023-01-15",
                "analyte_specs": [],
            },
        )
        assert response.status_code == 422

    def test_create_analyzer_spec_missing_tae_rejected(self):
        """Analyte spec missing TAE should fail validation with 422."""
        response = client.post(
            "/api/catalog/analyzers",
            json={
                "manufacturer": "Heska",
                "model_name": "Element DC",
                "category": "biochemistry",
                "wavelength_nm": 500.0,
                "resolution_od": 0.005,
                "path_length_mm": 8.0,
                "publication_date": "2022-06-01",
                "analyte_specs": [
                    {
                        "analyte_name": "BUN",
                        "species": "Cat",
                        "tae_percent": None,
                        "lod": 1.0,
                        "reportable_range_low": 5.0,
                        "reportable_range_high": 80.0,
                        "data_source": "manufacturer",
                    }
                ],
            },
        )
        assert response.status_code == 422

    def test_create_analyzer_spec_invalid_category_rejected(self):
        """Invalid category value should be rejected with 422."""
        response = client.post(
            "/api/catalog/analyzers",
            json={
                "manufacturer": "IDEXX",
                "model_name": "Test",
                "category": "invalid_category",
                "wavelength_nm": 340.0,
                "resolution_od": 0.01,
                "path_length_mm": 10.0,
                "publication_date": "2023-01-15",
                "analyte_specs": [
                    {
                        "analyte_name": "ALB",
                        "species": "Dog",
                        "tae_percent": 10.0,
                        "lod": 0.5,
                        "reportable_range_low": 1.0,
                        "reportable_range_high": 8.0,
                        "data_source": "manufacturer",
                    }
                ],
            },
        )
        assert response.status_code == 422


# =============================================================================
# POST /api/catalog/literature Tests
# =============================================================================


class TestCreateLiteratureEntry:
    """Tests for the POST /api/catalog/literature endpoint."""

    def test_create_valid_literature_entry(self):
        """Create literature entry with all mandatory fields returns 201."""
        import uuid
        unique_id = uuid.uuid4().hex[:8]
        response = client.post(
            "/api/catalog/literature",
            json={
                "analyte_name": "BUN",
                "species": "Cat",
                "measured_value_low": 15.0,
                "measured_value_high": 35.0,
                "unit": "mg/dL",
                "authors": f"Johnson A, Brown B ({unique_id})",
                "title": f"Feline BUN reference ranges - {unique_id}",
                "journal": "J Vet Int Med",
                "year": 2021,
                "volume": "35",
                "pages": "200-210",
                "doi": "10.1111/jvim.99999",
                "sample_size": 100,
                "breed_composition": {"Persian": 30, "Siamese": 40, "Mixed": 30},
                "age_range_min": 1.0,
                "age_range_max": 15.0,
                "age_unit": "years",
                "sex_distribution": {"male": 50, "female": 50},
            },
        )
        assert response.status_code == 201
        data = response.json()
        assert data["analyte_name"] == "BUN"
        assert data["species"] == "Cat"
        assert data["source_type"] == "literature"
        assert data["sample_size"] == 100

    def test_duplicate_literature_entry_rejected(self):
        """Duplicate entry (same analyte + species + citation) returns 409."""
        import uuid
        unique_id = uuid.uuid4().hex[:8]
        payload = {
            "analyte_name": "CREA",
            "species": "Dog",
            "measured_value_low": 0.5,
            "measured_value_high": 1.8,
            "unit": "mg/dL",
            "authors": f"Unique Author ({unique_id})",
            "title": f"Canine creatinine study - {unique_id}",
            "journal": "Vet Path",
            "year": 2022,
            "pages": "50-60",
            "sample_size": 30,
            "age_range_min": 2.0,
            "age_range_max": 8.0,
            "age_unit": "years",
        }
        # First submission should succeed
        resp1 = client.post("/api/catalog/literature", json=payload)
        assert resp1.status_code == 201

        # Second submission with same data should be rejected as duplicate
        resp2 = client.post("/api/catalog/literature", json=payload)
        assert resp2.status_code == 409

    def test_literature_entry_missing_mandatory_fields_rejected(self):
        """Missing mandatory fields should return 422."""
        response = client.post(
            "/api/catalog/literature",
            json={
                "analyte_name": "ALB",
                "species": "Dog",
                "unit": "g/dL",
                "authors": "Test",
                "title": "Test",
                "journal": "Test",
                "year": 2020,
                "sample_size": 50,
                "age_range_min": 1.0,
                "age_range_max": 10.0,
                "age_unit": "years",
            },
        )
        # Missing measured_value_low/high and doi/pages
        assert response.status_code == 422

    def test_literature_entry_small_sample_size_rejected(self):
        """sample_size < 10 should return 422."""
        response = client.post(
            "/api/catalog/literature",
            json={
                "analyte_name": "GLU",
                "species": "Horse",
                "measured_value_low": 60.0,
                "measured_value_high": 120.0,
                "unit": "mg/dL",
                "authors": "Test Author",
                "title": "Small study",
                "journal": "Test Journal",
                "year": 2023,
                "pages": "1-5",
                "sample_size": 5,
                "age_range_min": 1.0,
                "age_range_max": 10.0,
                "age_unit": "years",
            },
        )
        assert response.status_code == 422


# =============================================================================
# POST /api/catalog/filter Tests
# =============================================================================


class TestFilterCatalog:
    """Tests for the POST /api/catalog/filter endpoint."""

    def test_filter_returns_result_structure(self):
        """Filter should return records, total_count, and optional empty_message."""
        response = client.post("/api/catalog/filter", json={})
        assert response.status_code == 200
        data = response.json()
        assert "records" in data
        assert "total_count" in data
        assert isinstance(data["records"], list)
        assert isinstance(data["total_count"], int)

    def test_filter_by_manufacturer(self):
        """Filter by manufacturer should use AND logic."""
        # First create an analyzer to filter
        client.post(
            "/api/catalog/analyzers",
            json={
                "manufacturer": "Sysmex",
                "model_name": "XN-V",
                "category": "hematology",
                "wavelength_nm": 633.0,
                "resolution_od": 0.005,
                "path_length_mm": 5.0,
                "publication_date": "2022-03-01",
                "analyte_specs": [
                    {
                        "analyte_name": "WBC",
                        "species": "Dog",
                        "tae_percent": 15.0,
                        "lod": 0.1,
                        "reportable_range_low": 0.5,
                        "reportable_range_high": 100.0,
                        "data_source": "manufacturer",
                    }
                ],
            },
        )

        # Filter by Sysmex
        response = client.post(
            "/api/catalog/filter",
            json={"manufacturer": "Sysmex"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["total_count"] >= 1
        for record in data["records"]:
            assert "Sysmex" in record["manufacturer"]

    def test_filter_no_matches_returns_empty_message(self):
        """Filter with no matches should include empty_message."""
        response = client.post(
            "/api/catalog/filter",
            json={"manufacturer": "NonExistentManufacturer"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["total_count"] == 0
        assert data["empty_message"] is not None
        assert "No matching records" in data["empty_message"]

    def test_filter_with_search_text(self):
        """Filter with search_text should do case-insensitive substring match."""
        response = client.post(
            "/api/catalog/filter",
            json={"search_text": "alb"},
        )
        assert response.status_code == 200
        data = response.json()
        # All returned records should have ALB in analyte_name
        for record in data["records"]:
            assert "alb" in record["analyte_name"].lower()

    def test_filter_with_sort(self):
        """Filter with sort_by should sort results."""
        response = client.post(
            "/api/catalog/filter",
            json={"sort_by": "tae_percent", "sort_order": "desc"},
        )
        assert response.status_code == 200
        data = response.json()
        if len(data["records"]) >= 2:
            # Verify descending order
            tae_values = [r["tae_percent"] for r in data["records"]]
            assert tae_values == sorted(tae_values, reverse=True)


# =============================================================================
# POST /api/catalog/filter/reset Tests
# =============================================================================


class TestResetFilters:
    """Tests for the POST /api/catalog/filter/reset endpoint."""

    def test_reset_returns_all_records(self):
        """Reset should return all records (no filters applied)."""
        response = client.post("/api/catalog/filter/reset")
        assert response.status_code == 200
        data = response.json()
        assert "records" in data
        assert "total_count" in data
        assert isinstance(data["records"], list)


# =============================================================================
# GET /api/catalog/species-references Tests
# =============================================================================


class TestSpeciesReferences:
    """Tests for the GET /api/catalog/species-references endpoint."""

    def test_species_reference_with_analyte(self):
        """Get specific analyte reference for a species."""
        response = client.get(
            "/api/catalog/species-references",
            params={"species": "Dog", "analyte": "ALB"},
        )
        assert response.status_code == 200
        data = response.json()
        assert "available" in data

    def test_species_reference_invalid_species(self):
        """Invalid species should return unavailable reference."""
        response = client.get(
            "/api/catalog/species-references",
            params={"species": "Rabbit", "analyte": "ALB"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["available"] is False
        assert data["message"] is not None

    def test_species_reference_without_analyte(self):
        """Without analyte param, should return all references for species (or 404)."""
        response = client.get(
            "/api/catalog/species-references",
            params={"species": "Dog"},
        )
        # May be 200 with list or 404 if no data seeded
        assert response.status_code in [200, 404]


# =============================================================================
# GET /api/catalog/analytes Tests
# =============================================================================


class TestGetAnalytesBySpecies:
    """Tests for the GET /api/catalog/analytes endpoint."""

    def test_invalid_species_returns_404(self):
        """Invalid species should return 404."""
        response = client.get(
            "/api/catalog/analytes",
            params={"species": "Rabbit"},
        )
        assert response.status_code == 404

    def test_valid_species_returns_list_or_404(self):
        """Valid species returns list of analytes or 404 if no data."""
        response = client.get(
            "/api/catalog/analytes",
            params={"species": "Dog"},
        )
        # 200 with data or 404 if no references seeded
        assert response.status_code in [200, 404]
        if response.status_code == 200:
            assert isinstance(response.json(), list)
