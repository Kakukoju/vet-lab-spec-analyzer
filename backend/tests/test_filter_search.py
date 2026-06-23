"""Unit tests for the Spec_Catalog filtering and search functionality (Task 2.4)."""

import pytest
from datetime import date
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.models.database import Base
from backend.models.analyzer_spec import AnalyzerSpec, AnalyzerCategory
from backend.models.analyte_spec import AnalyteSpec, DataSource, Species
from backend.services.spec_catalog import (
    FilterCriteria,
    FilterResult,
    FilteredRecord,
    filter_records,
    reset_filters,
    SORTABLE_COLUMNS,
)


@pytest.fixture
def session():
    """Create an in-memory SQLite session for testing."""
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine)
    sess = TestSession()
    yield sess
    sess.close()


@pytest.fixture
def populated_session(session):
    """Session with sample analyzer and analyte spec data for filter testing."""
    # Analyzer 1: IDEXX Catalyst One (biochemistry)
    analyzer1 = AnalyzerSpec(
        manufacturer="IDEXX",
        model_name="Catalyst One",
        category=AnalyzerCategory.BIOCHEMISTRY,
        wavelength_nm=540.0,
        resolution_od=0.01,
        path_length_mm=10.0,
        publication_date=date(2022, 1, 15),
    )
    session.add(analyzer1)
    session.flush()

    session.add(AnalyteSpec(
        analyzer_id=analyzer1.id,
        analyte_name="ALB",
        species=Species.DOG,
        tae_percent=10.0,
        lod=0.5,
        loq=1.0,
        reportable_range_low=1.0,
        reportable_range_high=6.0,
        cv_percent=3.5,
        data_source=DataSource.MANUFACTURER,
        uncertainty_note=None,
    ))
    session.add(AnalyteSpec(
        analyzer_id=analyzer1.id,
        analyte_name="BUN",
        species=Species.DOG,
        tae_percent=15.0,
        lod=2.0,
        loq=4.0,
        reportable_range_low=5.0,
        reportable_range_high=130.0,
        cv_percent=4.0,
        data_source=DataSource.MANUFACTURER,
        uncertainty_note=None,
    ))
    session.add(AnalyteSpec(
        analyzer_id=analyzer1.id,
        analyte_name="ALB",
        species=Species.CAT,
        tae_percent=12.0,
        lod=0.4,
        loq=0.8,
        reportable_range_low=0.8,
        reportable_range_high=5.5,
        cv_percent=4.2,
        data_source=DataSource.MANUFACTURER,
        uncertainty_note=None,
    ))

    # Analyzer 2: Heska Element DC (immunology)
    analyzer2 = AnalyzerSpec(
        manufacturer="Heska",
        model_name="Element DC",
        category=AnalyzerCategory.IMMUNOLOGY,
        wavelength_nm=630.0,
        resolution_od=0.005,
        path_length_mm=8.0,
        publication_date=date(2021, 6, 10),
    )
    session.add(analyzer2)
    session.flush()

    session.add(AnalyteSpec(
        analyzer_id=analyzer2.id,
        analyte_name="ALB",
        species=Species.DOG,
        tae_percent=8.0,
        lod=0.3,
        loq=0.6,
        reportable_range_low=0.5,
        reportable_range_high=7.0,
        cv_percent=2.8,
        data_source=DataSource.MANUFACTURER,
        uncertainty_note=None,
    ))
    session.add(AnalyteSpec(
        analyzer_id=analyzer2.id,
        analyte_name="CREA",
        species=Species.HORSE,
        tae_percent=20.0,
        lod=0.1,
        loq=0.3,
        reportable_range_low=0.2,
        reportable_range_high=15.0,
        cv_percent=5.0,
        data_source=DataSource.MANUFACTURER,
        uncertainty_note="High variation in equine samples",
    ))

    # Analyzer 3: Abaxis/Zoetis VetScan (hematology)
    analyzer3 = AnalyzerSpec(
        manufacturer="Abaxis/Zoetis",
        model_name="VetScan VS2",
        category=AnalyzerCategory.HEMATOLOGY,
        wavelength_nm=450.0,
        resolution_od=0.02,
        path_length_mm=5.0,
        publication_date=date(2023, 3, 20),
    )
    session.add(analyzer3)
    session.flush()

    session.add(AnalyteSpec(
        analyzer_id=analyzer3.id,
        analyte_name="GLU",
        species=Species.AVIAN,
        tae_percent=18.0,
        lod=5.0,
        loq=10.0,
        reportable_range_low=10.0,
        reportable_range_high=500.0,
        cv_percent=6.0,
        data_source=DataSource.LITERATURE,
        uncertainty_note=None,
    ))

    session.commit()
    return session


class TestFilterRecordsBasic:
    """Tests for basic filter_records functionality."""

    def test_no_criteria_returns_all_records(self, populated_session):
        result = filter_records(FilterCriteria(), session=populated_session)
        assert isinstance(result, FilterResult)
        assert result.total_count == 6
        assert result.empty_message is None

    def test_returns_filter_result_dataclass(self, populated_session):
        result = filter_records(FilterCriteria(), session=populated_session)
        assert isinstance(result, FilterResult)
        assert isinstance(result.records, list)
        for record in result.records:
            assert isinstance(record, FilteredRecord)


class TestFilterByManufacturer:
    """Tests for manufacturer filtering."""

    def test_filter_by_exact_manufacturer(self, populated_session):
        criteria = FilterCriteria(manufacturer="IDEXX")
        result = filter_records(criteria, session=populated_session)
        assert result.total_count == 3
        for record in result.records:
            assert record.manufacturer == "IDEXX"

    def test_filter_by_manufacturer_case_insensitive(self, populated_session):
        criteria = FilterCriteria(manufacturer="idexx")
        result = filter_records(criteria, session=populated_session)
        assert result.total_count == 3

    def test_filter_by_manufacturer_substring(self, populated_session):
        criteria = FilterCriteria(manufacturer="Abaxis")
        result = filter_records(criteria, session=populated_session)
        assert result.total_count == 1
        assert result.records[0].manufacturer == "Abaxis/Zoetis"


class TestFilterByModel:
    """Tests for model name filtering."""

    def test_filter_by_model(self, populated_session):
        criteria = FilterCriteria(model="Catalyst")
        result = filter_records(criteria, session=populated_session)
        assert result.total_count == 3
        for record in result.records:
            assert "Catalyst" in record.model_name

    def test_filter_by_model_case_insensitive(self, populated_session):
        criteria = FilterCriteria(model="element")
        result = filter_records(criteria, session=populated_session)
        assert result.total_count == 2


class TestFilterByCategory:
    """Tests for category filtering."""

    def test_filter_by_biochemistry(self, populated_session):
        criteria = FilterCriteria(category="biochemistry")
        result = filter_records(criteria, session=populated_session)
        assert result.total_count == 3
        for record in result.records:
            assert record.category == "biochemistry"

    def test_filter_by_immunology(self, populated_session):
        criteria = FilterCriteria(category="immunology")
        result = filter_records(criteria, session=populated_session)
        assert result.total_count == 2

    def test_filter_by_invalid_category_returns_empty(self, populated_session):
        criteria = FilterCriteria(category="invalid_category")
        result = filter_records(criteria, session=populated_session)
        assert result.total_count == 0
        assert result.empty_message is not None


class TestFilterBySpecies:
    """Tests for species filtering."""

    def test_filter_by_dog(self, populated_session):
        criteria = FilterCriteria(species="Dog")
        result = filter_records(criteria, session=populated_session)
        assert result.total_count == 3  # ALB Dog (IDEXX), BUN Dog (IDEXX), ALB Dog (Heska)
        for record in result.records:
            assert record.species == "Dog"

    def test_filter_by_horse(self, populated_session):
        criteria = FilterCriteria(species="Horse")
        result = filter_records(criteria, session=populated_session)
        assert result.total_count == 1
        assert result.records[0].analyte_name == "CREA"

    def test_filter_by_invalid_species_returns_empty(self, populated_session):
        criteria = FilterCriteria(species="Fish")
        result = filter_records(criteria, session=populated_session)
        assert result.total_count == 0
        assert result.empty_message is not None


class TestFilterByAnalyte:
    """Tests for analyte name filtering."""

    def test_filter_by_analyte_name(self, populated_session):
        criteria = FilterCriteria(analyte="ALB")
        result = filter_records(criteria, session=populated_session)
        assert result.total_count == 3
        for record in result.records:
            assert record.analyte_name == "ALB"

    def test_filter_by_nonexistent_analyte(self, populated_session):
        criteria = FilterCriteria(analyte="NONEXIST")
        result = filter_records(criteria, session=populated_session)
        assert result.total_count == 0
        assert result.empty_message is not None


class TestAnalyteSubstringSearch:
    """Tests for case-insensitive substring search on analyte name."""

    def test_search_substring_case_insensitive(self, populated_session):
        criteria = FilterCriteria(search_text="alb")
        result = filter_records(criteria, session=populated_session)
        assert result.total_count == 3
        for record in result.records:
            assert "ALB" in record.analyte_name.upper()

    def test_search_single_character(self, populated_session):
        # "B" should match ALB, BUN
        criteria = FilterCriteria(search_text="B")
        result = filter_records(criteria, session=populated_session)
        assert result.total_count >= 3  # ALB (3 records) + BUN (1)

    def test_search_partial_name(self, populated_session):
        criteria = FilterCriteria(search_text="GLU")
        result = filter_records(criteria, session=populated_session)
        assert result.total_count == 1
        assert result.records[0].analyte_name == "GLU"

    def test_search_no_match(self, populated_session):
        criteria = FilterCriteria(search_text="XYZ")
        result = filter_records(criteria, session=populated_session)
        assert result.total_count == 0
        assert result.empty_message is not None


class TestAndLogicFiltering:
    """Tests for AND logic across multiple criteria."""

    def test_manufacturer_and_species(self, populated_session):
        criteria = FilterCriteria(manufacturer="IDEXX", species="Dog")
        result = filter_records(criteria, session=populated_session)
        assert result.total_count == 2  # ALB Dog + BUN Dog from IDEXX
        for record in result.records:
            assert record.manufacturer == "IDEXX"
            assert record.species == "Dog"

    def test_manufacturer_and_analyte(self, populated_session):
        criteria = FilterCriteria(manufacturer="IDEXX", analyte="ALB")
        result = filter_records(criteria, session=populated_session)
        assert result.total_count == 2  # ALB Dog + ALB Cat from IDEXX
        for record in result.records:
            assert record.manufacturer == "IDEXX"
            assert record.analyte_name == "ALB"

    def test_manufacturer_species_analyte(self, populated_session):
        criteria = FilterCriteria(manufacturer="IDEXX", species="Dog", analyte="ALB")
        result = filter_records(criteria, session=populated_session)
        assert result.total_count == 1
        record = result.records[0]
        assert record.manufacturer == "IDEXX"
        assert record.species == "Dog"
        assert record.analyte_name == "ALB"

    def test_all_criteria_no_match(self, populated_session):
        criteria = FilterCriteria(
            manufacturer="IDEXX",
            species="Avian",
            analyte="ALB",
        )
        result = filter_records(criteria, session=populated_session)
        assert result.total_count == 0
        assert result.empty_message is not None


class TestSorting:
    """Tests for sorting by numeric metric columns."""

    def test_sort_by_tae_percent_ascending(self, populated_session):
        criteria = FilterCriteria(sort_by="tae_percent", sort_order="asc")
        result = filter_records(criteria, session=populated_session)
        tae_values = [r.tae_percent for r in result.records]
        assert tae_values == sorted(tae_values)

    def test_sort_by_tae_percent_descending(self, populated_session):
        criteria = FilterCriteria(sort_by="tae_percent", sort_order="desc")
        result = filter_records(criteria, session=populated_session)
        tae_values = [r.tae_percent for r in result.records]
        assert tae_values == sorted(tae_values, reverse=True)

    def test_sort_by_lod_ascending(self, populated_session):
        criteria = FilterCriteria(sort_by="lod", sort_order="asc")
        result = filter_records(criteria, session=populated_session)
        lod_values = [r.lod for r in result.records]
        assert lod_values == sorted(lod_values)

    def test_sort_by_cv_percent_with_nulls(self, populated_session):
        criteria = FilterCriteria(sort_by="cv_percent", sort_order="asc")
        result = filter_records(criteria, session=populated_session)
        # nulls should be last
        cv_values = [r.cv_percent for r in result.records]
        non_null = [v for v in cv_values if v is not None]
        assert non_null == sorted(non_null)

    def test_invalid_sort_column_uses_default(self, populated_session):
        criteria = FilterCriteria(sort_by="invalid_column")
        result = filter_records(criteria, session=populated_session)
        # Should not error, uses default sort (by analyte_name)
        assert result.total_count == 6

    def test_sortable_columns_list(self):
        expected = ["tae_percent", "lod", "loq", "reportable_range_low",
                    "reportable_range_high", "cv_percent"]
        assert SORTABLE_COLUMNS == expected


class TestEmptyResultMessage:
    """Tests for informative empty result messages."""

    def test_message_indicates_zero_match_criterion(self, populated_session):
        criteria = FilterCriteria(manufacturer="NonexistentMfr")
        result = filter_records(criteria, session=populated_session)
        assert result.empty_message is not None
        assert "NonexistentMfr" in result.empty_message
        assert "zero records" in result.empty_message.lower() or "zero" in result.empty_message.lower()

    def test_message_for_combination_with_no_match(self, populated_session):
        # Individual criteria match, but combination doesn't
        criteria = FilterCriteria(manufacturer="IDEXX", species="Avian")
        result = filter_records(criteria, session=populated_session)
        assert result.empty_message is not None
        assert "combination" in result.empty_message.lower() or "criteria" in result.empty_message.lower()

    def test_no_message_when_results_exist(self, populated_session):
        criteria = FilterCriteria(manufacturer="IDEXX")
        result = filter_records(criteria, session=populated_session)
        assert result.empty_message is None


class TestResetFilters:
    """Tests for reset_filters functionality."""

    def test_reset_returns_all_records(self, populated_session):
        result = reset_filters(session=populated_session)
        assert isinstance(result, FilterResult)
        assert result.total_count == 6
        assert result.empty_message is None

    def test_reset_equivalent_to_empty_criteria(self, populated_session):
        reset_result = reset_filters(session=populated_session)
        empty_criteria_result = filter_records(FilterCriteria(), session=populated_session)
        assert reset_result.total_count == empty_criteria_result.total_count


class TestFilteredRecordFields:
    """Tests that FilteredRecord contains all expected joined fields."""

    def test_record_has_all_fields(self, populated_session):
        result = filter_records(FilterCriteria(), session=populated_session)
        record = result.records[0]
        assert record.analyte_spec_id is not None
        assert record.analyzer_id is not None
        assert record.manufacturer is not None
        assert record.model_name is not None
        assert record.category is not None
        assert record.analyte_name is not None
        assert record.species is not None
        assert record.tae_percent is not None
        assert record.lod is not None
        assert record.reportable_range_low is not None
        assert record.reportable_range_high is not None
        assert record.data_source is not None

    def test_record_with_uncertainty_note(self, populated_session):
        criteria = FilterCriteria(analyte="CREA")
        result = filter_records(criteria, session=populated_session)
        assert result.total_count == 1
        assert result.records[0].uncertainty_note == "High variation in equine samples"
