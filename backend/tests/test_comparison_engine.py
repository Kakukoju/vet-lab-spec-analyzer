"""Unit tests for Comparison Engine (Task 6.1).

Tests compare_analyzers(), find_shared_analytes(), and check_tae_exceedance().
Requirements: R5.5, R5.6, R5.7, R5.8
"""

import pytest
from datetime import date

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.models.database import Base
from backend.models.analyzer_spec import AnalyzerSpec, AnalyzerCategory
from backend.models.analyte_spec import AnalyteSpec, DataSource, Species
from backend.services.comparison_engine import (
    ComparisonError,
    ComparisonRow,
    ComparisonTable,
    NoSharedAnalytesResult,
    TaeWarning,
    check_tae_exceedance,
    compare_analyzers,
    find_shared_analytes,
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


def _create_analyzer(session, manufacturer: str, model_name: str, analytes: list[dict]) -> AnalyzerSpec:
    """Helper to create an analyzer with associated analyte specs."""
    analyzer = AnalyzerSpec(
        manufacturer=manufacturer,
        model_name=model_name,
        category=AnalyzerCategory.BIOCHEMISTRY,
        wavelength_nm=340.0,
        resolution_od=0.01,
        path_length_mm=10.0,
        publication_date=date(2023, 1, 1),
    )
    session.add(analyzer)
    session.flush()

    for analyte_data in analytes:
        spec = AnalyteSpec(
            analyzer_id=analyzer.id,
            analyte_name=analyte_data["analyte_name"],
            species=Species(analyte_data.get("species", "Dog")),
            tae_percent=analyte_data.get("tae_percent", 10.0),
            lod=analyte_data.get("lod", 0.5),
            loq=analyte_data.get("loq"),
            reportable_range_low=analyte_data.get("reportable_range_low", 1.0),
            reportable_range_high=analyte_data.get("reportable_range_high", 50.0),
            cv_percent=analyte_data.get("cv_percent"),
            data_source=DataSource(analyte_data.get("data_source", "manufacturer")),
            uncertainty_note=analyte_data.get("uncertainty_note"),
        )
        session.add(spec)

    session.commit()
    return analyzer


class TestFindSharedAnalytes:
    """Tests for find_shared_analytes function."""

    def test_shared_analytes_basic(self, db_session):
        """Two models with overlapping analytes returns the intersection."""
        a1 = _create_analyzer(db_session, "IDEXX", "Model A", [
            {"analyte_name": "ALB"},
            {"analyte_name": "BUN"},
            {"analyte_name": "GLU"},
        ])
        a2 = _create_analyzer(db_session, "Heska", "Model B", [
            {"analyte_name": "BUN"},
            {"analyte_name": "GLU"},
            {"analyte_name": "CREA"},
        ])

        shared = find_shared_analytes(db_session, [a1.id, a2.id])
        assert shared == ["BUN", "GLU"]

    def test_no_shared_analytes(self, db_session):
        """Two models with no overlapping analytes returns empty list."""
        a1 = _create_analyzer(db_session, "IDEXX", "Model A", [
            {"analyte_name": "ALB"},
        ])
        a2 = _create_analyzer(db_session, "Heska", "Model B", [
            {"analyte_name": "BUN"},
        ])

        shared = find_shared_analytes(db_session, [a1.id, a2.id])
        assert shared == []

    def test_shared_analytes_with_species_filter(self, db_session):
        """Species filter restricts shared analyte discovery."""
        a1 = _create_analyzer(db_session, "IDEXX", "Model A", [
            {"analyte_name": "ALB", "species": "Dog"},
            {"analyte_name": "BUN", "species": "Cat"},
        ])
        a2 = _create_analyzer(db_session, "Heska", "Model B", [
            {"analyte_name": "ALB", "species": "Dog"},
            {"analyte_name": "BUN", "species": "Dog"},
        ])

        # Filter by Dog: only ALB is shared
        shared = find_shared_analytes(db_session, [a1.id, a2.id], species="Dog")
        assert shared == ["ALB"]

    def test_three_models_intersection(self, db_session):
        """Three models: only analytes in ALL three are returned."""
        a1 = _create_analyzer(db_session, "IDEXX", "M1", [
            {"analyte_name": "ALB"},
            {"analyte_name": "BUN"},
            {"analyte_name": "GLU"},
        ])
        a2 = _create_analyzer(db_session, "Heska", "M2", [
            {"analyte_name": "ALB"},
            {"analyte_name": "BUN"},
            {"analyte_name": "CREA"},
        ])
        a3 = _create_analyzer(db_session, "Sysmex", "M3", [
            {"analyte_name": "BUN"},
            {"analyte_name": "CREA"},
            {"analyte_name": "GLU"},
        ])

        shared = find_shared_analytes(db_session, [a1.id, a2.id, a3.id])
        assert shared == ["BUN"]

    def test_empty_model_ids(self, db_session):
        """Empty model_ids returns empty list."""
        shared = find_shared_analytes(db_session, [])
        assert shared == []


class TestCompareAnalyzers:
    """Tests for compare_analyzers function."""

    def test_compare_two_models_with_shared_analytes(self, db_session):
        """Comparison of two models with shared analytes produces a ComparisonTable."""
        a1 = _create_analyzer(db_session, "IDEXX", "Catalyst", [
            {"analyte_name": "ALB", "tae_percent": 10.0, "lod": 0.5, "cv_percent": 3.0},
            {"analyte_name": "BUN", "tae_percent": 12.0, "lod": 1.0, "cv_percent": 4.0},
        ])
        a2 = _create_analyzer(db_session, "Heska", "Element", [
            {"analyte_name": "ALB", "tae_percent": 11.0, "lod": 0.6, "cv_percent": 3.5},
            {"analyte_name": "BUN", "tae_percent": 13.0, "lod": 1.2, "cv_percent": 4.5},
        ])

        result = compare_analyzers(db_session, [a1.id, a2.id])

        assert isinstance(result, ComparisonTable)
        assert len(result.columns) == 2
        assert "IDEXX Catalyst" in result.columns
        assert "Heska Element" in result.columns
        assert "ALB" in result.rows
        assert "BUN" in result.rows

        # Check row data
        alb_idexx = result.rows["ALB"]["IDEXX Catalyst"]
        assert alb_idexx.tae_percent == 10.0
        assert alb_idexx.lod == 0.5
        assert alb_idexx.cv_percent == 3.0

    def test_compare_returns_no_shared_result(self, db_session):
        """Comparison with no shared analytes returns NoSharedAnalytesResult."""
        a1 = _create_analyzer(db_session, "IDEXX", "M1", [
            {"analyte_name": "ALB"},
        ])
        a2 = _create_analyzer(db_session, "Heska", "M2", [
            {"analyte_name": "CREA"},
        ])

        result = compare_analyzers(db_session, [a1.id, a2.id])

        assert isinstance(result, NoSharedAnalytesResult)
        assert "No common analytes" in result.message
        assert "IDEXX M1" in result.analytes_per_model
        assert "ALB" in result.analytes_per_model["IDEXX M1"]
        assert "Heska M2" in result.analytes_per_model
        assert "CREA" in result.analytes_per_model["Heska M2"]

    def test_compare_too_few_models(self, db_session):
        """Fewer than 2 models raises ComparisonError."""
        a1 = _create_analyzer(db_session, "IDEXX", "M1", [
            {"analyte_name": "ALB"},
        ])

        with pytest.raises(ComparisonError) as exc_info:
            compare_analyzers(db_session, [a1.id])

        assert "At least 2" in exc_info.value.message

    def test_compare_too_many_models(self, db_session):
        """More than 10 models raises ComparisonError."""
        analyzers = []
        for i in range(11):
            a = _create_analyzer(db_session, f"Mfg{i}", f"M{i}", [
                {"analyte_name": "ALB"},
            ])
            analyzers.append(a)

        model_ids = [a.id for a in analyzers]

        with pytest.raises(ComparisonError) as exc_info:
            compare_analyzers(db_session, model_ids)

        assert "Maximum 10" in exc_info.value.message

    def test_compare_nonexistent_model_ids(self, db_session):
        """Non-existent model IDs raise ComparisonError."""
        a1 = _create_analyzer(db_session, "IDEXX", "M1", [
            {"analyte_name": "ALB"},
        ])

        with pytest.raises(ComparisonError) as exc_info:
            compare_analyzers(db_session, [a1.id, 9999])

        assert "not found" in exc_info.value.message

    def test_compare_with_baseline_spec(self, db_session):
        """Including baseline_spec adds a Baseline_Spec column."""
        a1 = _create_analyzer(db_session, "IDEXX", "M1", [
            {"analyte_name": "ALB", "tae_percent": 10.0, "lod": 0.5},
        ])
        a2 = _create_analyzer(db_session, "Heska", "M2", [
            {"analyte_name": "ALB", "tae_percent": 11.0, "lod": 0.6},
        ])

        baseline = {
            "analyte": "ALB",
            "species": "Dog",
            "minimum_slope": 0.05,
            "lod": 0.3,
            "min_tae_percent": 8.0,
            "curve_model": "linear",
            "reportable_range": (0.5, 6.0),
            "influencing_factors": [],
        }

        result = compare_analyzers(
            db_session, [a1.id, a2.id],
            include_baseline=True,
            baseline_spec=baseline,
        )

        assert isinstance(result, ComparisonTable)
        assert "Baseline_Spec" in result.columns
        assert "Baseline_Spec" in result.rows["ALB"]
        baseline_row = result.rows["ALB"]["Baseline_Spec"]
        assert baseline_row.lod == 0.3
        assert baseline_row.tae_percent == 8.0
        assert baseline_row.curve_model == "linear"

    def test_compare_with_baseline_tae_exceedance_generates_warning(self, db_session):
        """Baseline TAE exceeding reference generates a TaeWarning."""
        a1 = _create_analyzer(db_session, "IDEXX", "M1", [
            {"analyte_name": "ALB", "tae_percent": 8.0, "lod": 0.5},
        ])
        a2 = _create_analyzer(db_session, "Heska", "M2", [
            {"analyte_name": "ALB", "tae_percent": 9.0, "lod": 0.6},
        ])

        # Baseline TAE is 12.0, exceeding both references (8.0, 9.0)
        baseline = {
            "min_tae_percent": 12.0,
            "lod": 0.4,
            "reportable_range": (1.0, 50.0),
            "curve_model": "linear",
            "influencing_factors": [
                {"factor": "temperature_variation", "uncertainty_percent": 4.0},
                {"factor": "reagent_stability", "uncertainty_percent": 3.0},
            ],
        }

        result = compare_analyzers(
            db_session, [a1.id, a2.id],
            include_baseline=True,
            baseline_spec=baseline,
        )

        assert isinstance(result, ComparisonTable)
        assert len(result.warnings) == 2  # Exceeds both models

        # Verify warning details
        warning = result.warnings[0]
        assert warning.analyte == "ALB"
        assert warning.baseline_tae == 12.0
        assert warning.difference > 0
        assert "temperature_variation" in warning.top_influencing_factors

    def test_compare_with_analyte_filter(self, db_session):
        """Analyte filter restricts which shared analytes appear."""
        a1 = _create_analyzer(db_session, "IDEXX", "M1", [
            {"analyte_name": "ALB"},
            {"analyte_name": "BUN"},
            {"analyte_name": "GLU"},
        ])
        a2 = _create_analyzer(db_session, "Heska", "M2", [
            {"analyte_name": "ALB"},
            {"analyte_name": "BUN"},
            {"analyte_name": "GLU"},
        ])

        result = compare_analyzers(
            db_session, [a1.id, a2.id], analytes=["ALB", "GLU"]
        )

        assert isinstance(result, ComparisonTable)
        assert "ALB" in result.rows
        assert "GLU" in result.rows
        assert "BUN" not in result.rows

    def test_compare_collects_footnotes(self, db_session):
        """Comparison table includes footnotes from data sources."""
        a1 = _create_analyzer(db_session, "IDEXX", "M1", [
            {"analyte_name": "ALB", "uncertainty_note": "Calibration uncertainty ±5%"},
        ])
        a2 = _create_analyzer(db_session, "Heska", "M2", [
            {"analyte_name": "ALB"},
        ])

        result = compare_analyzers(db_session, [a1.id, a2.id])

        assert isinstance(result, ComparisonTable)
        assert len(result.footnotes) > 0
        # Check uncertainty note is included in footnotes
        assert any("Calibration uncertainty" in fn for fn in result.footnotes)


class TestCheckTaeExceedance:
    """Tests for check_tae_exceedance function."""

    def test_no_exceedance_returns_none(self):
        """When baseline TAE <= reference TAE, returns None."""
        result = check_tae_exceedance(
            baseline_tae=8.0,
            reference_tae=10.0,
            analyte="ALB",
            influencing_factors=[],
        )
        assert result is None

    def test_equal_tae_returns_none(self):
        """When baseline TAE equals reference TAE, returns None."""
        result = check_tae_exceedance(
            baseline_tae=10.0,
            reference_tae=10.0,
            analyte="ALB",
            influencing_factors=[],
        )
        assert result is None

    def test_exceedance_returns_warning(self):
        """When baseline TAE > reference TAE, returns TaeWarning."""
        result = check_tae_exceedance(
            baseline_tae=15.0,
            reference_tae=10.0,
            analyte="ALB",
            influencing_factors=[
                {"factor": "temperature_variation", "uncertainty_percent": 5.0},
                {"factor": "reagent_stability", "uncertainty_percent": 3.0},
            ],
        )

        assert result is not None
        assert isinstance(result, TaeWarning)
        assert result.analyte == "ALB"
        assert result.baseline_tae == 15.0
        assert result.reference_tae == 10.0
        assert result.difference == 5.0
        assert "temperature_variation" in result.top_influencing_factors
        assert "reagent_stability" in result.top_influencing_factors

    def test_exceedance_top_factors_limited_to_three(self):
        """Top influencing factors are capped at 3."""
        result = check_tae_exceedance(
            baseline_tae=20.0,
            reference_tae=10.0,
            analyte="BUN",
            influencing_factors=[
                {"factor": "factor_A", "uncertainty_percent": 10.0},
                {"factor": "factor_B", "uncertainty_percent": 8.0},
                {"factor": "factor_C", "uncertainty_percent": 6.0},
                {"factor": "factor_D", "uncertainty_percent": 4.0},
                {"factor": "factor_E", "uncertainty_percent": 2.0},
            ],
        )

        assert result is not None
        assert len(result.top_influencing_factors) == 3
        # Should be sorted by contribution: A, B, C
        assert result.top_influencing_factors == ["factor_A", "factor_B", "factor_C"]

    def test_exceedance_with_no_influencing_factors(self):
        """Exceedance with empty influencing_factors still works."""
        result = check_tae_exceedance(
            baseline_tae=12.0,
            reference_tae=10.0,
            analyte="GLU",
            influencing_factors=None,
        )

        assert result is not None
        assert result.difference == 2.0
        assert result.top_influencing_factors == []

    def test_exceedance_with_string_factors(self):
        """Influencing factors can be plain strings."""
        result = check_tae_exceedance(
            baseline_tae=12.0,
            reference_tae=10.0,
            analyte="GLU",
            influencing_factors=["temperature", "reagent", "matrix"],
        )

        assert result is not None
        assert len(result.top_influencing_factors) == 3
