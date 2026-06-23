"""Unit tests for Spec_Catalog literature entry service (Task 2.3)."""

from datetime import date

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.models.database import Base
from backend.models.analyte_spec import AnalyteSpec, DataSource, Species
from backend.models.analyzer_spec import AnalyzerSpec, AnalyzerCategory
from backend.models.literature_entry import LiteratureEntry
from backend.services.spec_catalog import (
    ValidationError,
    DuplicateEntryError,
    add_literature_entry,
    _compute_overlap_ratio,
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
def valid_literature_data():
    """Minimal valid literature entry data."""
    return {
        "analyte_name": "ALB",
        "species": "Dog",
        "measured_value_low": 2.5,
        "measured_value_high": 4.0,
        "unit": "g/dL",
        "authors": "Smith J, Jones K",
        "title": "Canine Albumin Reference Intervals",
        "journal": "J Vet Clin Pathol",
        "year": 2023,
        "volume": "52",
        "pages": "100-110",
        "doi": "10.1111/vcp.12345",
        "sample_size": 50,
        "breed_composition": {"Labrador": 20, "Beagle": 15, "Mixed": 15},
        "age_range_min": 1.0,
        "age_range_max": 10.0,
        "age_unit": "years",
        "sex_distribution": {"male": 25, "female": 25},
    }


@pytest.fixture
def session_with_manufacturer_data(session):
    """Session with a manufacturer AnalyteSpec for overlap testing."""
    # Create an analyzer spec first
    analyzer = AnalyzerSpec(
        manufacturer="IDEXX",
        model_name="Catalyst One",
        category=AnalyzerCategory.BIOCHEMISTRY,
        wavelength_nm=540.0,
        resolution_od=0.01,
        path_length_mm=10.0,
        publication_date=date(2023, 1, 15),
    )
    session.add(analyzer)
    session.flush()

    # Create manufacturer analyte spec for ALB, Dog
    mfr_spec = AnalyteSpec(
        analyzer_id=analyzer.id,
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
    )
    session.add(mfr_spec)
    session.commit()
    return session


class TestValidation:
    """Tests for mandatory field validation."""

    def test_rejects_missing_analyte_name(self, session, valid_literature_data):
        del valid_literature_data["analyte_name"]
        with pytest.raises(ValidationError) as exc_info:
            add_literature_entry(valid_literature_data, session=session)
        assert "analyte_name" in exc_info.value.missing_fields

    def test_rejects_missing_species(self, session, valid_literature_data):
        del valid_literature_data["species"]
        with pytest.raises(ValidationError) as exc_info:
            add_literature_entry(valid_literature_data, session=session)
        assert "species" in exc_info.value.missing_fields

    def test_rejects_missing_unit(self, session, valid_literature_data):
        del valid_literature_data["unit"]
        with pytest.raises(ValidationError) as exc_info:
            add_literature_entry(valid_literature_data, session=session)
        assert "unit" in exc_info.value.missing_fields

    def test_rejects_missing_authors(self, session, valid_literature_data):
        del valid_literature_data["authors"]
        with pytest.raises(ValidationError) as exc_info:
            add_literature_entry(valid_literature_data, session=session)
        assert "authors" in exc_info.value.missing_fields

    def test_rejects_missing_title(self, session, valid_literature_data):
        del valid_literature_data["title"]
        with pytest.raises(ValidationError) as exc_info:
            add_literature_entry(valid_literature_data, session=session)
        assert "title" in exc_info.value.missing_fields

    def test_rejects_missing_journal(self, session, valid_literature_data):
        del valid_literature_data["journal"]
        with pytest.raises(ValidationError) as exc_info:
            add_literature_entry(valid_literature_data, session=session)
        assert "journal" in exc_info.value.missing_fields

    def test_rejects_missing_year(self, session, valid_literature_data):
        del valid_literature_data["year"]
        with pytest.raises(ValidationError) as exc_info:
            add_literature_entry(valid_literature_data, session=session)
        assert "year" in exc_info.value.missing_fields

    def test_rejects_missing_both_measured_values(self, session, valid_literature_data):
        del valid_literature_data["measured_value_low"]
        del valid_literature_data["measured_value_high"]
        with pytest.raises(ValidationError) as exc_info:
            add_literature_entry(valid_literature_data, session=session)
        assert "measured_value_low or measured_value_high" in exc_info.value.missing_fields

    def test_accepts_only_measured_value_low(self, session, valid_literature_data):
        del valid_literature_data["measured_value_high"]
        entry = add_literature_entry(valid_literature_data, session=session)
        assert entry.measured_value_low == 2.5
        assert entry.measured_value_high is None

    def test_accepts_only_measured_value_high(self, session, valid_literature_data):
        del valid_literature_data["measured_value_low"]
        entry = add_literature_entry(valid_literature_data, session=session)
        assert entry.measured_value_low is None
        assert entry.measured_value_high == 4.0

    def test_rejects_missing_both_doi_and_pages(self, session, valid_literature_data):
        del valid_literature_data["doi"]
        del valid_literature_data["pages"]
        with pytest.raises(ValidationError) as exc_info:
            add_literature_entry(valid_literature_data, session=session)
        assert "doi or pages" in exc_info.value.missing_fields

    def test_accepts_only_doi(self, session, valid_literature_data):
        del valid_literature_data["pages"]
        entry = add_literature_entry(valid_literature_data, session=session)
        assert entry.doi == "10.1111/vcp.12345"
        assert entry.pages is None

    def test_accepts_only_pages(self, session, valid_literature_data):
        del valid_literature_data["doi"]
        entry = add_literature_entry(valid_literature_data, session=session)
        assert entry.pages == "100-110"
        assert entry.doi is None

    def test_rejects_missing_sample_size(self, session, valid_literature_data):
        del valid_literature_data["sample_size"]
        with pytest.raises(ValidationError) as exc_info:
            add_literature_entry(valid_literature_data, session=session)
        assert "sample_size" in exc_info.value.missing_fields

    def test_reports_multiple_missing_fields(self, session):
        data = {"species": "Dog", "sample_size": 15}
        with pytest.raises(ValidationError) as exc_info:
            add_literature_entry(data, session=session)
        # Should report multiple missing fields
        assert len(exc_info.value.missing_fields) > 1

    def test_rejects_empty_string_fields(self, session, valid_literature_data):
        valid_literature_data["analyte_name"] = "  "
        with pytest.raises(ValidationError) as exc_info:
            add_literature_entry(valid_literature_data, session=session)
        assert "analyte_name" in exc_info.value.missing_fields

    def test_rejects_invalid_species(self, session, valid_literature_data):
        valid_literature_data["species"] = "Fish"
        with pytest.raises(ValidationError) as exc_info:
            add_literature_entry(valid_literature_data, session=session)
        assert "Invalid species" in exc_info.value.message


class TestSampleSizeValidation:
    """Tests for sample_size >= 10 validation."""

    def test_rejects_sample_size_below_10(self, session, valid_literature_data):
        valid_literature_data["sample_size"] = 5
        with pytest.raises(ValidationError) as exc_info:
            add_literature_entry(valid_literature_data, session=session)
        assert "sample_size must be at least 10" in exc_info.value.message

    def test_rejects_sample_size_of_9(self, session, valid_literature_data):
        valid_literature_data["sample_size"] = 9
        with pytest.raises(ValidationError) as exc_info:
            add_literature_entry(valid_literature_data, session=session)
        assert "sample_size must be at least 10" in exc_info.value.message

    def test_accepts_sample_size_of_10(self, session, valid_literature_data):
        valid_literature_data["sample_size"] = 10
        entry = add_literature_entry(valid_literature_data, session=session)
        assert entry.sample_size == 10

    def test_accepts_sample_size_above_10(self, session, valid_literature_data):
        valid_literature_data["sample_size"] = 100
        entry = add_literature_entry(valid_literature_data, session=session)
        assert entry.sample_size == 100


class TestDuplicateDetection:
    """Tests for duplicate entry rejection."""

    def test_rejects_duplicate_entry(self, session, valid_literature_data):
        # First entry succeeds
        add_literature_entry(valid_literature_data, session=session)

        # Same data again should fail
        with pytest.raises(DuplicateEntryError) as exc_info:
            add_literature_entry(valid_literature_data, session=session)
        assert "already exists" in exc_info.value.message
        assert "ALB" in exc_info.value.message
        assert "Dog" in exc_info.value.message

    def test_allows_different_analyte_same_citation(self, session, valid_literature_data):
        add_literature_entry(valid_literature_data, session=session)

        # Different analyte with same citation should succeed
        valid_literature_data["analyte_name"] = "BUN"
        entry = add_literature_entry(valid_literature_data, session=session)
        assert entry.analyte_name == "BUN"

    def test_allows_different_species_same_citation(self, session, valid_literature_data):
        add_literature_entry(valid_literature_data, session=session)

        # Different species with same citation should succeed
        valid_literature_data["species"] = "Cat"
        entry = add_literature_entry(valid_literature_data, session=session)
        assert entry.species == Species.CAT

    def test_allows_same_analyte_species_different_citation(self, session, valid_literature_data):
        add_literature_entry(valid_literature_data, session=session)

        # Same analyte+species but different authors/year/title should succeed
        valid_literature_data["authors"] = "Brown A, White B"
        valid_literature_data["year"] = 2024
        valid_literature_data["title"] = "Updated Canine ALB Ranges"
        entry = add_literature_entry(valid_literature_data, session=session)
        assert entry.authors == "Brown A, White B"


class TestSourceType:
    """Tests for source type distinction."""

    def test_source_type_always_literature(self, session, valid_literature_data):
        entry = add_literature_entry(valid_literature_data, session=session)
        assert entry.source_type == "literature"

    def test_source_type_not_overridable(self, session, valid_literature_data):
        # Even if caller passes a different source_type, it should be "literature"
        valid_literature_data["source_type"] = "manufacturer"
        entry = add_literature_entry(valid_literature_data, session=session)
        assert entry.source_type == "literature"


class TestOverlapCheck:
    """Tests for overlap calculation and Uncertainty_Note attachment."""

    def test_no_uncertainty_note_when_no_manufacturer_data(self, session, valid_literature_data):
        # No manufacturer data exists, so no overlap check needed
        entry = add_literature_entry(valid_literature_data, session=session)
        assert entry._uncertainty_note is None

    def test_no_uncertainty_note_when_overlap_above_50_percent(
        self, session_with_manufacturer_data, valid_literature_data
    ):
        # Manufacturer range: [1.0, 6.0], Literature range: [2.5, 4.0]
        # intersection = [2.5, 4.0] → length = 1.5
        # union = [1.0, 6.0] → length = 5.0
        # overlap = 1.5/5.0 = 30% → below 50%, so NOTE IS attached
        # Let's adjust to make overlap > 50%:
        valid_literature_data["measured_value_low"] = 1.0
        valid_literature_data["measured_value_high"] = 6.0
        entry = add_literature_entry(valid_literature_data, session=session_with_manufacturer_data)
        # Exact match: overlap = 5.0/5.0 = 100%
        assert entry._uncertainty_note is None

    def test_uncertainty_note_when_overlap_below_50_percent(
        self, session_with_manufacturer_data, valid_literature_data
    ):
        # Manufacturer range: [1.0, 6.0]
        # Literature range: [8.0, 12.0] → no overlap
        valid_literature_data["measured_value_low"] = 8.0
        valid_literature_data["measured_value_high"] = 12.0
        entry = add_literature_entry(valid_literature_data, session=session_with_manufacturer_data)
        assert entry._uncertainty_note is not None
        assert "below the 50% threshold" in entry._uncertainty_note
        assert "0.0%" in entry._uncertainty_note

    def test_uncertainty_note_with_partial_overlap(
        self, session_with_manufacturer_data, valid_literature_data
    ):
        # Manufacturer range: [1.0, 6.0]
        # Literature range: [5.0, 15.0]
        # intersection = [5.0, 6.0] → length = 1.0
        # union = [1.0, 15.0] → length = 14.0
        # overlap = 1.0/14.0 ≈ 7.1% → below 50%
        valid_literature_data["measured_value_low"] = 5.0
        valid_literature_data["measured_value_high"] = 15.0
        entry = add_literature_entry(valid_literature_data, session=session_with_manufacturer_data)
        assert entry._uncertainty_note is not None
        assert "divergence" in entry._uncertainty_note

    def test_creates_literature_analyte_spec_with_note(
        self, session_with_manufacturer_data, valid_literature_data
    ):
        # Manufacturer range: [1.0, 6.0]
        # Literature range: [8.0, 12.0] → no overlap → note created
        valid_literature_data["measured_value_low"] = 8.0
        valid_literature_data["measured_value_high"] = 12.0
        add_literature_entry(valid_literature_data, session=session_with_manufacturer_data)

        # Verify a literature-sourced AnalyteSpec was created with the note
        lit_spec = (
            session_with_manufacturer_data.query(AnalyteSpec)
            .filter(
                AnalyteSpec.analyte_name == "ALB",
                AnalyteSpec.species == Species.DOG,
                AnalyteSpec.data_source == DataSource.LITERATURE,
            )
            .first()
        )
        assert lit_spec is not None
        assert lit_spec.uncertainty_note is not None
        assert "below the 50% threshold" in lit_spec.uncertainty_note
        assert lit_spec.reportable_range_low == 8.0
        assert lit_spec.reportable_range_high == 12.0


class TestOverlapRatioComputation:
    """Tests for the _compute_overlap_ratio helper."""

    def test_complete_overlap(self):
        # Both ranges identical
        assert _compute_overlap_ratio(1.0, 5.0, 1.0, 5.0) == 1.0

    def test_no_overlap(self):
        # Ranges don't intersect
        assert _compute_overlap_ratio(1.0, 3.0, 5.0, 8.0) == 0.0

    def test_partial_overlap(self):
        # [2.0, 6.0] vs [4.0, 8.0]
        # intersection = [4.0, 6.0] = 2.0
        # union = [2.0, 8.0] = 6.0
        # ratio = 2/6 ≈ 0.333
        ratio = _compute_overlap_ratio(2.0, 6.0, 4.0, 8.0)
        assert abs(ratio - 1 / 3) < 0.001

    def test_lit_contained_in_manufacturer(self):
        # [3.0, 4.0] vs [1.0, 6.0]
        # intersection = [3.0, 4.0] = 1.0
        # union = [1.0, 6.0] = 5.0
        # ratio = 1/5 = 0.2
        ratio = _compute_overlap_ratio(3.0, 4.0, 1.0, 6.0)
        assert abs(ratio - 0.2) < 0.001

    def test_manufacturer_contained_in_lit(self):
        # [1.0, 10.0] vs [3.0, 5.0]
        # intersection = [3.0, 5.0] = 2.0
        # union = [1.0, 10.0] = 9.0
        # ratio = 2/9 ≈ 0.222
        ratio = _compute_overlap_ratio(1.0, 10.0, 3.0, 5.0)
        assert abs(ratio - 2 / 9) < 0.001

    def test_single_point_lit(self):
        # Only low is given: treated as point [2.0, 2.0]
        # vs [1.0, 5.0]
        # intersection = [2.0, 2.0] = 0.0 (point)
        # union = [1.0, 5.0] = 4.0
        # ratio = 0/4 = 0.0
        ratio = _compute_overlap_ratio(2.0, None, 1.0, 5.0)
        assert ratio == 0.0

    def test_swapped_lit_bounds(self):
        # If low > high, function should handle it
        # [6.0, 2.0] → effective [2.0, 6.0] vs [4.0, 8.0]
        ratio = _compute_overlap_ratio(6.0, 2.0, 4.0, 8.0)
        expected = _compute_overlap_ratio(2.0, 6.0, 4.0, 8.0)
        assert abs(ratio - expected) < 0.001


class TestSuccessfulEntry:
    """Tests for successful literature entry creation."""

    def test_creates_entry_with_all_fields(self, session, valid_literature_data):
        entry = add_literature_entry(valid_literature_data, session=session)
        assert entry.id is not None
        assert entry.analyte_name == "ALB"
        assert entry.species == Species.DOG
        assert entry.measured_value_low == 2.5
        assert entry.measured_value_high == 4.0
        assert entry.unit == "g/dL"
        assert entry.authors == "Smith J, Jones K"
        assert entry.title == "Canine Albumin Reference Intervals"
        assert entry.journal == "J Vet Clin Pathol"
        assert entry.year == 2023
        assert entry.volume == "52"
        assert entry.pages == "100-110"
        assert entry.doi == "10.1111/vcp.12345"
        assert entry.sample_size == 50
        assert entry.breed_composition == {"Labrador": 20, "Beagle": 15, "Mixed": 15}
        assert entry.age_range_min == 1.0
        assert entry.age_range_max == 10.0
        assert entry.age_unit == "years"
        assert entry.sex_distribution == {"male": 25, "female": 25}
        assert entry.source_type == "literature"

    def test_creates_entry_with_species_enum(self, session, valid_literature_data):
        valid_literature_data["species"] = Species.CAT
        entry = add_literature_entry(valid_literature_data, session=session)
        assert entry.species == Species.CAT

    def test_entry_persisted_in_database(self, session, valid_literature_data):
        add_literature_entry(valid_literature_data, session=session)
        count = session.query(LiteratureEntry).count()
        assert count == 1
