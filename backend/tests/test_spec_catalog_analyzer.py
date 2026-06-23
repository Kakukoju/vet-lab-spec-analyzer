"""Unit tests for Spec_Catalog service - analyzer specifications (Task 2.2).

Tests add_analyzer_spec(), get_analyzer_specs(), get_supported_manufacturers(),
and validation rejection with specific error messages.
"""

import pytest
from datetime import date

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.models.database import Base
from backend.models.analyzer_spec import AnalyzerSpec, AnalyzerCategory
from backend.models.analyte_spec import AnalyteSpec, DataSource, Species
from backend.services.spec_catalog import (
    add_analyzer_spec,
    get_analyzer_specs,
    get_supported_manufacturers,
    ValidationError,
    SUPPORTED_MANUFACTURERS,
)


@pytest.fixture
def db_session():
    """Create an in-memory SQLite database session for testing."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    TestSession = sessionmaker(bind=engine)
    session = TestSession()
    yield session
    session.close()


def _valid_analyzer_data() -> dict:
    """Return a minimal valid analyzer spec data dictionary."""
    return {
        "manufacturer": "IDEXX",
        "model_name": "Catalyst One",
        "category": "biochemistry",
        "wavelength_nm": 340.0,
        "resolution_od": 0.01,
        "path_length_mm": 10.0,
        "publication_date": date(2023, 6, 15),
        "analyte_specs": [
            {
                "analyte_name": "ALB",
                "species": "Dog",
                "tae_percent": 10.0,
                "lod": 0.5,
                "loq": 1.0,
                "reportable_range_low": 1.0,
                "reportable_range_high": 6.0,
                "cv_percent": 3.5,
                "data_source": "manufacturer",
                "uncertainty_note": None,
            }
        ],
    }


class TestAddAnalyzerSpec:
    """Tests for add_analyzer_spec function."""

    def test_add_valid_spec(self, db_session):
        """Successfully add a valid analyzer spec with one analyte."""
        data = _valid_analyzer_data()
        result = add_analyzer_spec(data, session=db_session)

        assert result.id is not None
        assert result.manufacturer == "IDEXX"
        assert result.model_name == "Catalyst One"
        assert result.category == AnalyzerCategory.BIOCHEMISTRY
        assert result.wavelength_nm == 340.0
        assert result.resolution_od == 0.01
        assert result.path_length_mm == 10.0
        assert result.publication_date == date(2023, 6, 15)
        assert len(result.analyte_specs) == 1
        assert result.analyte_specs[0].analyte_name == "ALB"
        assert result.analyte_specs[0].tae_percent == 10.0

    def test_add_spec_with_multiple_analytes(self, db_session):
        """Add analyzer spec with multiple analyte specs."""
        data = _valid_analyzer_data()
        data["analyte_specs"].append({
            "analyte_name": "BUN",
            "species": "Cat",
            "tae_percent": 15.0,
            "lod": 1.0,
            "loq": 2.0,
            "reportable_range_low": 5.0,
            "reportable_range_high": 80.0,
            "cv_percent": 4.0,
            "data_source": "manufacturer",
            "uncertainty_note": None,
        })
        result = add_analyzer_spec(data, session=db_session)

        assert len(result.analyte_specs) == 2
        analyte_names = [a.analyte_name for a in result.analyte_specs]
        assert "ALB" in analyte_names
        assert "BUN" in analyte_names

    def test_add_spec_with_string_date(self, db_session):
        """Accept publication_date as ISO string."""
        data = _valid_analyzer_data()
        data["publication_date"] = "2023-06-15"
        result = add_analyzer_spec(data, session=db_session)

        assert result.publication_date == date(2023, 6, 15)

    def test_add_spec_strips_whitespace(self, db_session):
        """Manufacturer and model_name are stripped of leading/trailing whitespace."""
        data = _valid_analyzer_data()
        data["manufacturer"] = "  Heska  "
        data["model_name"] = "  Element DC5X  "
        result = add_analyzer_spec(data, session=db_session)

        assert result.manufacturer == "Heska"
        assert result.model_name == "Element DC5X"

    def test_add_spec_all_supported_manufacturers(self, db_session):
        """All supported manufacturers can be used."""
        for manufacturer in SUPPORTED_MANUFACTURERS:
            data = _valid_analyzer_data()
            data["manufacturer"] = manufacturer
            data["model_name"] = f"Model-{manufacturer}"
            result = add_analyzer_spec(data, session=db_session)
            assert result.manufacturer == manufacturer

    def test_add_spec_optional_analyte_fields(self, db_session):
        """Optional fields (loq, cv_percent, uncertainty_note) can be None."""
        data = _valid_analyzer_data()
        data["analyte_specs"][0]["loq"] = None
        data["analyte_specs"][0]["cv_percent"] = None
        data["analyte_specs"][0]["uncertainty_note"] = None
        result = add_analyzer_spec(data, session=db_session)

        analyte = result.analyte_specs[0]
        assert analyte.loq is None
        assert analyte.cv_percent is None
        assert analyte.uncertainty_note is None

    def test_add_spec_immunology_category(self, db_session):
        """Immunology category is accepted."""
        data = _valid_analyzer_data()
        data["category"] = "immunology"
        result = add_analyzer_spec(data, session=db_session)
        assert result.category == AnalyzerCategory.IMMUNOLOGY

    def test_add_spec_hematology_category(self, db_session):
        """Hematology category is accepted."""
        data = _valid_analyzer_data()
        data["category"] = "hematology"
        result = add_analyzer_spec(data, session=db_session)
        assert result.category == AnalyzerCategory.HEMATOLOGY


class TestAddAnalyzerSpecValidation:
    """Tests for validation rejection with error messages (R5.3)."""

    def test_reject_missing_manufacturer(self, db_session):
        """Reject if manufacturer is missing."""
        data = _valid_analyzer_data()
        del data["manufacturer"]

        with pytest.raises(ValidationError) as exc_info:
            add_analyzer_spec(data, session=db_session)
        assert "manufacturer" in exc_info.value.message

    def test_reject_manufacturer_too_long(self, db_session):
        """Reject if manufacturer exceeds 100 characters."""
        data = _valid_analyzer_data()
        data["manufacturer"] = "A" * 101

        with pytest.raises(ValidationError) as exc_info:
            add_analyzer_spec(data, session=db_session)
        assert "100 characters" in exc_info.value.message

    def test_reject_model_name_too_long(self, db_session):
        """Reject if model_name exceeds 100 characters."""
        data = _valid_analyzer_data()
        data["model_name"] = "B" * 101

        with pytest.raises(ValidationError) as exc_info:
            add_analyzer_spec(data, session=db_session)
        assert "100 characters" in exc_info.value.message

    def test_reject_invalid_category(self, db_session):
        """Reject if category is not biochemistry/immunology/hematology."""
        data = _valid_analyzer_data()
        data["category"] = "genetics"

        with pytest.raises(ValidationError) as exc_info:
            add_analyzer_spec(data, session=db_session)
        assert "category" in exc_info.value.message

    def test_reject_no_analyte_specs(self, db_session):
        """Reject if no analyte specs are provided."""
        data = _valid_analyzer_data()
        data["analyte_specs"] = []

        with pytest.raises(ValidationError) as exc_info:
            add_analyzer_spec(data, session=db_session)
        assert "at least one analyte" in exc_info.value.message

    def test_reject_analyte_missing_tae(self, db_session):
        """Reject if analyte is missing tae_percent."""
        data = _valid_analyzer_data()
        del data["analyte_specs"][0]["tae_percent"]

        with pytest.raises(ValidationError) as exc_info:
            add_analyzer_spec(data, session=db_session)
        assert "tae_percent" in exc_info.value.message

    def test_reject_analyte_missing_lod(self, db_session):
        """Reject if analyte is missing lod."""
        data = _valid_analyzer_data()
        del data["analyte_specs"][0]["lod"]

        with pytest.raises(ValidationError) as exc_info:
            add_analyzer_spec(data, session=db_session)
        assert "lod" in exc_info.value.message

    def test_reject_analyte_missing_reportable_range_low(self, db_session):
        """Reject if analyte is missing reportable_range_low."""
        data = _valid_analyzer_data()
        del data["analyte_specs"][0]["reportable_range_low"]

        with pytest.raises(ValidationError) as exc_info:
            add_analyzer_spec(data, session=db_session)
        assert "reportable_range_low" in exc_info.value.message

    def test_reject_analyte_missing_reportable_range_high(self, db_session):
        """Reject if analyte is missing reportable_range_high."""
        data = _valid_analyzer_data()
        del data["analyte_specs"][0]["reportable_range_high"]

        with pytest.raises(ValidationError) as exc_info:
            add_analyzer_spec(data, session=db_session)
        assert "reportable_range_high" in exc_info.value.message

    def test_reject_multiple_missing_fields(self, db_session):
        """Error message lists all missing required fields."""
        data = _valid_analyzer_data()
        del data["manufacturer"]
        del data["model_name"]

        with pytest.raises(ValidationError) as exc_info:
            add_analyzer_spec(data, session=db_session)
        error_msg = exc_info.value.message
        assert "manufacturer" in error_msg
        assert "model_name" in error_msg

    def test_reject_empty_manufacturer_string(self, db_session):
        """Reject if manufacturer is an empty string."""
        data = _valid_analyzer_data()
        data["manufacturer"] = ""

        with pytest.raises(ValidationError) as exc_info:
            add_analyzer_spec(data, session=db_session)
        assert "manufacturer" in exc_info.value.message

    def test_reject_negative_wavelength(self, db_session):
        """Reject if wavelength_nm is non-positive."""
        data = _valid_analyzer_data()
        data["wavelength_nm"] = -5.0

        with pytest.raises(ValidationError) as exc_info:
            add_analyzer_spec(data, session=db_session)
        assert "wavelength_nm" in exc_info.value.message

    def test_reject_missing_analyte_specs_key(self, db_session):
        """Reject if analyte_specs key is entirely missing."""
        data = _valid_analyzer_data()
        del data["analyte_specs"]

        with pytest.raises(ValidationError) as exc_info:
            add_analyzer_spec(data, session=db_session)
        assert "at least one analyte" in exc_info.value.message


class TestGetAnalyzerSpecs:
    """Tests for get_analyzer_specs function."""

    def test_get_empty_catalog(self, db_session):
        """Return empty list when no specs exist."""
        result = get_analyzer_specs(session=db_session)
        assert result == []

    def test_get_all_specs(self, db_session):
        """Return all stored analyzer specs."""
        data1 = _valid_analyzer_data()
        data2 = _valid_analyzer_data()
        data2["manufacturer"] = "Heska"
        data2["model_name"] = "Element DC5X"

        add_analyzer_spec(data1, session=db_session)
        add_analyzer_spec(data2, session=db_session)

        result = get_analyzer_specs(session=db_session)
        assert len(result) == 2
        manufacturers = {s.manufacturer for s in result}
        assert "IDEXX" in manufacturers
        assert "Heska" in manufacturers

    def test_get_specs_includes_analytes(self, db_session):
        """Returned specs include their associated analyte specs."""
        data = _valid_analyzer_data()
        add_analyzer_spec(data, session=db_session)

        result = get_analyzer_specs(session=db_session)
        assert len(result) == 1
        assert len(result[0].analyte_specs) == 1
        assert result[0].analyte_specs[0].analyte_name == "ALB"


class TestSupportedManufacturers:
    """Tests for supported manufacturers list (R5.4)."""

    def test_includes_required_manufacturers(self):
        """All required manufacturers are in the supported list."""
        manufacturers = get_supported_manufacturers()
        assert "IDEXX" in manufacturers
        assert "Heska" in manufacturers
        assert "Abaxis/Zoetis" in manufacturers
        assert "Sysmex" in manufacturers
        assert "Horiba" in manufacturers

    def test_returns_copy(self):
        """get_supported_manufacturers returns a copy, not the original list."""
        result = get_supported_manufacturers()
        result.append("TestManufacturer")
        assert "TestManufacturer" not in get_supported_manufacturers()
