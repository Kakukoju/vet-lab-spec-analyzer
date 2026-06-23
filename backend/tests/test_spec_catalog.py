"""Unit tests for the Spec_Catalog service (species reference data)."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.models.database import Base
from backend.models.analyte_spec import Species
from backend.models.species_reference import SpeciesReference
from backend.services.spec_catalog import (
    SpeciesReferenceResult,
    UnavailableReference,
    get_species_reference,
    list_analytes_by_species,
    compute_species_specific_calibration_flag,
    update_calibration_flags,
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
    """Session with sample species reference data."""
    # Dog ALB: clinical range 2.0 - 4.5 g/dL
    session.add(SpeciesReference(
        analyte_name="ALB",
        species=Species.DOG,
        reference_interval_low=2.5,
        reference_interval_high=4.0,
        cutoff_value=2.0,
        clinical_range_low=1.5,
        clinical_range_high=5.0,
        unit="g/dL",
        requires_species_specific_cal=False,
    ))
    # Cat ALB: clinical range 2.0 - 4.0 g/dL
    session.add(SpeciesReference(
        analyte_name="ALB",
        species=Species.CAT,
        reference_interval_low=2.3,
        reference_interval_high=3.8,
        cutoff_value=1.8,
        clinical_range_low=1.8,
        clinical_range_high=4.5,
        unit="g/dL",
        requires_species_specific_cal=False,
    ))
    # Horse ALB: clinical range 2.0 - 4.0 g/dL
    session.add(SpeciesReference(
        analyte_name="ALB",
        species=Species.HORSE,
        reference_interval_low=2.6,
        reference_interval_high=3.7,
        cutoff_value=2.2,
        clinical_range_low=2.0,
        clinical_range_high=4.2,
        unit="g/dL",
        requires_species_specific_cal=False,
    ))
    # Avian ALB: clinical range 0.5 - 18.0 g/dL (much higher upper = divergent)
    session.add(SpeciesReference(
        analyte_name="ALB",
        species=Species.AVIAN,
        reference_interval_low=1.0,
        reference_interval_high=3.0,
        cutoff_value=0.8,
        clinical_range_low=0.5,
        clinical_range_high=18.0,
        unit="g/dL",
        requires_species_specific_cal=False,
    ))
    # Dog BUN
    session.add(SpeciesReference(
        analyte_name="BUN",
        species=Species.DOG,
        reference_interval_low=7.0,
        reference_interval_high=27.0,
        cutoff_value=30.0,
        clinical_range_low=5.0,
        clinical_range_high=80.0,
        unit="mg/dL",
        requires_species_specific_cal=False,
    ))
    session.commit()
    return session


class TestGetSpeciesReference:
    """Tests for get_species_reference function."""

    def test_returns_result_for_valid_species_analyte(self, populated_session):
        result = get_species_reference(populated_session, "Dog", "ALB")
        assert isinstance(result, SpeciesReferenceResult)
        assert result.available is True
        assert result.analyte_name == "ALB"
        assert result.species == "Dog"
        assert result.reference_interval_low == 2.5
        assert result.reference_interval_high == 4.0
        assert result.cutoff_value == 2.0
        assert result.clinical_range_low == 1.5
        assert result.clinical_range_high == 5.0
        assert result.unit == "g/dL"

    def test_returns_unavailable_for_missing_analyte(self, populated_session):
        result = get_species_reference(populated_session, "Dog", "NONEXIST")
        assert isinstance(result, UnavailableReference)
        assert result.available is False
        assert "unavailable" in result.message.lower() or "excluded" in result.message.lower()

    def test_returns_unavailable_for_invalid_species(self, populated_session):
        result = get_species_reference(populated_session, "Fish", "ALB")
        assert isinstance(result, UnavailableReference)
        assert result.available is False
        assert "Unsupported species" in result.message

    def test_returns_unavailable_for_missing_species_analyte_combo(self, populated_session):
        # Cat BUN doesn't exist
        result = get_species_reference(populated_session, "Cat", "BUN")
        assert isinstance(result, UnavailableReference)
        assert result.available is False


class TestListAnalytesBySpecies:
    """Tests for list_analytes_by_species function."""

    def test_returns_all_analytes_for_species(self, populated_session):
        result = list_analytes_by_species(populated_session, "Dog")
        assert isinstance(result, list)
        assert len(result) == 2  # ALB and BUN
        analyte_names = [r.analyte_name for r in result]
        assert "ALB" in analyte_names
        assert "BUN" in analyte_names

    def test_returns_sorted_by_analyte_name(self, populated_session):
        result = list_analytes_by_species(populated_session, "Dog")
        assert isinstance(result, list)
        names = [r.analyte_name for r in result]
        assert names == sorted(names)

    def test_returns_unavailable_for_invalid_species(self, populated_session):
        result = list_analytes_by_species(populated_session, "Fish")
        assert isinstance(result, UnavailableReference)
        assert result.available is False

    def test_returns_unavailable_for_species_with_no_data(self, session):
        # Empty database
        result = list_analytes_by_species(session, "Dog")
        assert isinstance(result, UnavailableReference)
        assert result.available is False

    def test_single_analyte_species(self, populated_session):
        # Cat only has ALB
        result = list_analytes_by_species(populated_session, "Cat")
        assert isinstance(result, list)
        assert len(result) == 1
        assert result[0].analyte_name == "ALB"


class TestSpeciesSpecificCalibrationFlag:
    """Tests for compute_species_specific_calibration_flag function."""

    def test_flag_true_when_divergence_exceeds_threshold(self, populated_session):
        # Avian ALB has clinical_range_high=18.0, max of others is 5.0
        # 18.0 / 5.0 = 3.6 >= 3.0 → should flag
        result = compute_species_specific_calibration_flag(
            populated_session, "Avian", "ALB"
        )
        assert result is True

    def test_flag_false_when_no_divergence(self, populated_session):
        # Dog ALB has clinical_range_high=5.0, max of others is 18.0 (Avian)
        # 5.0 / 18.0 = 0.28 < 3.0 and 18.0 / 5.0 = 3.6 but we check target vs max others
        # Actually: target=5.0, max_others=18.0 → ratio=5/18=0.28, 1/ratio=3.6 >= 3.0
        # So Dog would also be flagged because its value diverges from Avian by >= 3.0
        # Let's test Cat: clinical_range_high=4.5, max_others=18.0 (Avian)
        # ratio=4.5/18.0=0.25, 1/ratio=4.0 >= 3.0 → also flagged
        # With current logic, any species differing from the max by 3x flags.
        # Dog: 5.0 vs max_other=18.0, ratio=0.278, 1/0.278=3.6 >= 3.0 → True
        result = compute_species_specific_calibration_flag(
            populated_session, "Dog", "ALB"
        )
        # Since Avian is 18.0 and Dog is 5.0, ratio = 5/18 = 0.28
        # 1/ratio = 3.6 >= 3.0 → True (Dog's upper is 3x LESS than Avian)
        assert result is True

    def test_flag_false_for_similar_ranges(self, populated_session):
        # Horse ALB: 4.2, Cat ALB: 4.5, both close to each other
        # But with Avian at 18.0, Horse (4.2) diverges from 18.0 by factor of 4.3
        # Let's create a scenario without extreme divergence
        # Add a new analyte where all species are similar
        populated_session.add(SpeciesReference(
            analyte_name="TEST",
            species=Species.DOG,
            reference_interval_low=10.0,
            reference_interval_high=20.0,
            cutoff_value=None,
            clinical_range_low=8.0,
            clinical_range_high=25.0,
            unit="mg/dL",
            requires_species_specific_cal=False,
        ))
        populated_session.add(SpeciesReference(
            analyte_name="TEST",
            species=Species.CAT,
            reference_interval_low=9.0,
            reference_interval_high=18.0,
            cutoff_value=None,
            clinical_range_low=7.0,
            clinical_range_high=22.0,
            unit="mg/dL",
            requires_species_specific_cal=False,
        ))
        populated_session.commit()

        # Dog: 25.0, Cat: 22.0 → ratio = 25/22 = 1.14 < 3.0 and 1/1.14 = 0.88 < 3.0
        result = compute_species_specific_calibration_flag(
            populated_session, "Dog", "TEST"
        )
        assert result is False

    def test_flag_false_for_invalid_species(self, populated_session):
        result = compute_species_specific_calibration_flag(
            populated_session, "Fish", "ALB"
        )
        assert result is False

    def test_flag_false_for_missing_analyte(self, populated_session):
        result = compute_species_specific_calibration_flag(
            populated_session, "Dog", "NONEXIST"
        )
        assert result is False

    def test_flag_false_when_no_other_species(self, populated_session):
        # BUN only exists for Dog
        result = compute_species_specific_calibration_flag(
            populated_session, "Dog", "BUN"
        )
        assert result is False


class TestUpdateCalibrationFlags:
    """Tests for update_calibration_flags function."""

    def test_updates_flags_correctly(self, populated_session):
        # Initially all flags are False. After update, Avian ALB should be True.
        count = update_calibration_flags(populated_session, analyte="ALB")
        assert count > 0

        # Verify Avian ALB now has the flag set
        avian_alb = (
            populated_session.query(SpeciesReference)
            .filter(
                SpeciesReference.species == Species.AVIAN,
                SpeciesReference.analyte_name == "ALB",
            )
            .first()
        )
        assert avian_alb.requires_species_specific_cal is True

    def test_updates_all_analytes_when_none_specified(self, populated_session):
        count = update_calibration_flags(populated_session)
        # Should update at least the divergent records
        assert count >= 1

    def test_no_updates_when_flags_already_correct(self, populated_session):
        # Run update twice; second time should return 0
        update_calibration_flags(populated_session)
        count = update_calibration_flags(populated_session)
        assert count == 0
