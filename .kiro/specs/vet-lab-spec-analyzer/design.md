# Design Document: Vet Lab Spec Analyzer

## Overview

本系統為獸醫光學分析儀之規格設計工具，採前後端分離架構。後端使用 Python（FastAPI + NumPy）負責所有計算邏輯（baseline 規格計算、曲線擬合、影響因子分析、比較引擎），前端使用 TypeScript（React）提供使用者互動介面。系統核心價值在於根據光學解析度參數自動計算各 analyte 的 baseline 設計規格，並與主流廠商規格進行比較分析。

### Key Design Decisions

1. **前後端分離**：計算密集的作業（曲線擬合、不確定性分析、RSS 計算）全部由 Python/NumPy 處理，TypeScript 前端僅負責呈現與使用者互動。
2. **FastAPI 作為 API 層**：利用 Pydantic 型別驗證確保前後端數據一致性，同時提供自動 OpenAPI 文件。
3. **SQLite + SQLAlchemy 作為數據層**：適合單機使用的設計工具場景，不需要額外 DB 服務。
4. **NumPy + SciPy 進行數值計算**：曲線擬合使用 `scipy.optimize.curve_fit`，矩陣運算使用 NumPy。

## Architecture

### System Architecture Diagram

```mermaid
graph TB
    subgraph Frontend["Frontend (TypeScript/React)"]
        UI[Web UI Components]
        Forms[Input Forms]
        Tables[Result Tables]
        Export[Export Module]
        Filters[Filter/Search UI]
    end

    subgraph API["API Layer (Python/FastAPI)"]
        Router[API Router]
        Validators[Pydantic Validators]
        Serializers[Response Serializers]
    end

    subgraph Backend["Backend Computation (Python/NumPy)"]
        BC[Baseline_Calculator]
        CE[Comparison_Engine]
        CF[Curve Fitting Engine]
        UA[Uncertainty Analyzer]
    end

    subgraph Data["Data Layer (SQLite/SQLAlchemy)"]
        SC[Spec_Catalog]
        DB[(SQLite Database)]
    end

    UI --> Router
    Forms --> Router
    Filters --> Router
    Router --> Validators
    Validators --> BC
    Validators --> CE
    Validators --> SC
    BC --> CF
    BC --> UA
    BC --> SC
    CE --> SC
    SC --> DB
    Tables --> Router
    Export --> Router
```

### Request Flow

```mermaid
sequenceDiagram
    participant User
    participant Frontend as Frontend (TS/React)
    participant API as FastAPI
    participant Calc as Baseline_Calculator
    participant Catalog as Spec_Catalog
    participant DB as SQLite

    User->>Frontend: Input optical resolution & analyte params
    Frontend->>API: POST /api/baseline/compute
    API->>API: Pydantic validation
    API->>Catalog: Fetch species/analyte data
    Catalog->>DB: Query reference intervals
    DB-->>Catalog: Return data
    Catalog-->>API: Species data
    API->>Calc: compute_baseline(params, species_data)
    Calc->>Calc: NumPy calculations
    Calc-->>API: BaselineSpec result
    API-->>Frontend: JSON response
    Frontend-->>User: Render result table
```

## Components and Interfaces

### 1. Baseline_Calculator (Python/NumPy)

核心計算引擎，負責 baseline 規格推算。

```python
# baseline_calculator.py

from dataclasses import dataclass
from enum import Enum
import numpy as np
from typing import Optional

class CurveModel(Enum):
    LINEAR = "linear"
    QUADRATIC = "quadratic"
    LOGARITHMIC = "logarithmic"

@dataclass
class CalibrationParams:
    model: CurveModel
    coefficients: list[float]  # [a, b] for linear/log, [a, b, c] for quadratic

@dataclass
class BaselineSpec:
    analyte: str
    species: str
    minimum_slope: float
    lod: float  # Limit of Detection concentration
    max_concentration: float
    reportable_range: tuple[float, float]
    min_tae_percent: float
    optical_resolution: float
    curve_model: CurveModel
    flag_low_slope: bool  # True if slope < 0.001

@dataclass
class CurveFitResult:
    model: CurveModel
    coefficients: list[float]
    r_squared: float
    residuals: np.ndarray

@dataclass
class PiecewiseSegment:
    start_concentration: float
    end_concentration: float
    model: CurveModel
    coefficients: list[float]
    r_squared: float

class BaselineCalculator:
    """Core computation engine for optical baseline specs."""

    def compute_baseline(
        self,
        optical_resolution: float,
        calibration_params: CalibrationParams,
        species: str,
        analyte: str,
        clinical_range: tuple[float, float],
    ) -> BaselineSpec:
        """Compute baseline specification for a given analyte/species."""
        ...

    def compute_minimum_slope(
        self,
        optical_resolution: float,
        discrimination_threshold: float,
    ) -> float:
        """Calculate minimum slope: Optical_Resolution / discrimination_threshold."""
        ...

    def compute_concentration_increment(
        self,
        optical_resolution: float,
        slope: float,
    ) -> float:
        """ΔConcentration = Optical_Resolution / Slope"""
        ...

    def fit_curve(
        self,
        concentrations: np.ndarray,
        od_values: np.ndarray,
        model: CurveModel,
    ) -> CurveFitResult:
        """Fit a single curve model to data points."""
        ...

    def fit_all_models(
        self,
        concentrations: np.ndarray,
        od_values: np.ndarray,
    ) -> list[CurveFitResult]:
        """Fit all supported models and return results sorted by preference."""
        ...

    def recommend_model(
        self,
        fit_results: list[CurveFitResult],
        r_squared_threshold: float = 0.995,
    ) -> CurveFitResult | None:
        """Select best model: fewest params among those with R² >= threshold."""
        ...

    def compute_effective_slope(
        self,
        params: CalibrationParams,
        concentration: float,
    ) -> float:
        """Compute dOD/dC at a given concentration for non-linear models."""
        ...

    def identify_linear_range(
        self,
        concentrations: np.ndarray,
        od_values: np.ndarray,
        optical_resolution: float,
    ) -> tuple[float, float]:
        """Find concentration range where linear approximation holds."""
        ...

    def suggest_piecewise_model(
        self,
        concentrations: np.ndarray,
        od_values: np.ndarray,
        max_segments: int = 4,
    ) -> list[PiecewiseSegment]:
        """Suggest piecewise model when no single model achieves R² >= 0.995."""
        ...
```

### 2. Uncertainty Analyzer (Python/NumPy)

影響因子與不確定性計算模組。

```python
# uncertainty_analyzer.py

from dataclasses import dataclass
from enum import Enum
import numpy as np

class InfluencingFactor(Enum):
    WAVELENGTH = "wavelength_selection"
    PATH_LENGTH = "optical_path_length"
    TEMPERATURE = "temperature_variation"
    REAGENT_STABILITY = "reagent_stability"
    MATRIX_EFFECTS = "matrix_effects"

@dataclass
class FactorInput:
    factor: InfluencingFactor
    value: float | None  # None = missing data
    unit: str
    additional_params: dict  # e.g., {"temp_range_min": 20, "temp_range_max": 37}

@dataclass
class FactorContribution:
    factor: InfluencingFactor
    uncertainty_percent: float
    rank: int
    most_affected_range: tuple[float, float]  # concentration range
    status: str  # "computed" or "missing_data"

@dataclass
class UncertaintyBudget:
    factors: list[FactorContribution]
    combined_uncertainty_percent: float  # RSS of all computed factors
    excluded_factors: list[InfluencingFactor]  # factors with missing data
    warnings: list[str]

class UncertaintyAnalyzer:
    """Quantifies influence factors and computes uncertainty budgets."""

    def compute_temperature_drift(
        self,
        temp_range: tuple[float, float],
        analyte: str,
        calibration_params: 'CalibrationParams',
    ) -> tuple[float, float]:
        """Returns (OD_drift_per_degree, concentration_error_percent)."""
        ...

    def apply_beer_lambert(
        self,
        path_length_mm: float,
        extinction_coeff: float,
        concentration: float,
    ) -> float:
        """A = ε × l × C. Returns expected OD."""
        ...

    def compute_reagent_drift(
        self,
        stability_days: int,
        drift_rate_per_day: float,
    ) -> float:
        """Estimate max OD drift over stability period."""
        ...

    def compute_combined_uncertainty(
        self,
        factor_inputs: list[FactorInput],
        analyte: str,
        calibration_params: 'CalibrationParams',
    ) -> UncertaintyBudget:
        """RSS combination of all available factor contributions."""
        ...

    def generate_sensitivity_table(
        self,
        budget: UncertaintyBudget,
    ) -> list[dict]:
        """Generate ranked sensitivity analysis table rows."""
        ...
```

### 3. Spec_Catalog (Python + SQLAlchemy)

數據存取層，管理 analyte 規格、物種數據、廠商規格與文獻數據。

```python
# spec_catalog.py

from dataclasses import dataclass
from datetime import date
from sqlalchemy import Column, Integer, String, Float, JSON, ForeignKey
from sqlalchemy.orm import DeclarativeBase, relationship

class Base(DeclarativeBase):
    pass

class AnalyzerSpec(Base):
    __tablename__ = "analyzer_specs"

    id: int  # primary key
    manufacturer: str  # max 100 chars
    model_name: str  # max 100 chars
    category: str  # biochemistry | immunology | hematology
    wavelength_nm: float
    resolution_od: float
    path_length_mm: float
    publication_date: date
    analyte_specs: list  # relationship to AnalyteSpec

class AnalyteSpec(Base):
    __tablename__ = "analyte_specs"

    id: int
    analyzer_id: int  # FK to AnalyzerSpec
    analyte_name: str
    species: str
    tae_percent: float
    lod: float
    loq: float | None
    reportable_range_low: float
    reportable_range_high: float
    cv_percent: float | None
    data_source: str  # "manufacturer" | "literature"
    uncertainty_note: str | None

class SpeciesReference(Base):
    __tablename__ = "species_references"

    id: int
    analyte_name: str
    species: str  # Dog | Cat | Horse | Avian
    reference_interval_low: float
    reference_interval_high: float
    cutoff_value: float | None
    clinical_range_low: float  # lowest pathological low
    clinical_range_high: float  # highest pathological high
    unit: str
    requires_species_specific_cal: bool  # flagged if range differs 3x+

class LiteratureEntry(Base):
    __tablename__ = "literature_entries"

    id: int
    analyte_name: str
    species: str
    measured_value_low: float | None
    measured_value_high: float | None
    unit: str
    authors: str
    title: str
    journal: str
    year: int
    volume: str | None
    pages: str | None
    doi: str | None
    sample_size: int  # minimum 10
    breed_composition: dict  # JSON: {"Labrador": 5, "Beagle": 3, ...}
    age_range_min: float
    age_range_max: float
    age_unit: str
    sex_distribution: dict  # JSON: {"male": 10, "female": 12}
    source_type: str  # always "literature"
```

### 4. Comparison_Engine (Python/NumPy)

跨機型、跨物種規格比較引擎。

```python
# comparison_engine.py

from dataclasses import dataclass

@dataclass
class ComparisonRow:
    analyte: str
    species: str
    curve_model: str
    minimum_slope: float | None
    lod: float | None
    loq: float | None
    reportable_range: tuple[float, float] | None
    tae_percent: float | None
    cv_percent: float | None
    data_source: str
    uncertainty_notes: list[str]

@dataclass
class ComparisonTable:
    columns: list[str]  # analyzer model names (+ "Baseline_Spec" if available)
    rows: list[dict]  # analyte -> {model: ComparisonRow}
    footnotes: list[str]
    warnings: list[dict]  # TAE exceedance warnings

@dataclass
class ExportOptions:
    format: str  # "csv" | "pdf"
    include_citations: bool
    include_uncertainty_notes: bool
    include_computation_params: bool

class ComparisonEngine:
    """Cross-model and cross-species comparison logic."""

    def compare_analyzers(
        self,
        model_ids: list[int],
        species: str | None,
        analytes: list[str] | None,
        include_baseline: bool = False,
        baseline_spec: dict | None = None,
    ) -> ComparisonTable:
        """Generate side-by-side comparison table (max 10 models)."""
        ...

    def find_shared_analytes(
        self,
        model_ids: list[int],
    ) -> list[str]:
        """Find analytes common across all selected models."""
        ...

    def check_tae_exceedance(
        self,
        baseline_tae: float,
        reference_tae: float,
        analyte: str,
        influencing_factors: list,
    ) -> dict | None:
        """Flag analytes where user TAE exceeds reference."""
        ...

    def export_table(
        self,
        table: ComparisonTable,
        options: ExportOptions,
    ) -> bytes:
        """Export to CSV or PDF format."""
        ...
```

### 5. API Layer (Python/FastAPI)

REST API 路由定義。

```python
# api/routes.py

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field, validator

app = FastAPI(title="Vet Lab Spec Analyzer API")

# --- Request/Response Models ---

class BaselineRequest(BaseModel):
    optical_resolution: float = Field(..., gt=0, ge=0.001, le=0.1)
    analyte: str
    species: str  # Dog | Cat | Horse | Avian
    calibration_slope: float | None = None
    calibration_intercept: float | None = None
    curve_model: str = "linear"

class CurveFitRequest(BaseModel):
    analyte: str
    species: str
    concentrations: list[float] = Field(..., min_length=4)
    od_values: list[float] = Field(..., min_length=4)

class ComparisonRequest(BaseModel):
    model_ids: list[int] = Field(..., min_length=2, max_length=10)
    species: str | None = None
    analytes: list[str] | None = None
    include_baseline: bool = False

class UncertaintyRequest(BaseModel):
    analyte: str
    species: str
    factors: list[dict]  # FactorInput dicts
    calibration_params: dict

class FilterRequest(BaseModel):
    manufacturer: str | None = None
    model_name: str | None = None
    category: str | None = None
    species: str | None = None
    analyte: str | None = None
    curve_model: str | None = None
    sort_by: str | None = None
    sort_order: str = "asc"  # "asc" | "desc"
    search_text: str | None = None  # substring match on analyte

# --- Endpoints ---

# POST /api/baseline/compute -> BaselineSpec
# POST /api/curve-fit -> CurveFitResult[]
# POST /api/curve-fit/recommend -> CurveFitResult
# POST /api/uncertainty/compute -> UncertaintyBudget
# POST /api/comparison/compare -> ComparisonTable
# GET  /api/catalog/analytes?species={species} -> AnalyteSpec[]
# GET  /api/catalog/analyzers -> AnalyzerSpec[]
# POST /api/catalog/analyzers -> AnalyzerSpec (create)
# POST /api/catalog/literature -> LiteratureEntry (create)
# POST /api/catalog/filter -> FilteredResults
# GET  /api/catalog/species-references?species={species}&analyte={analyte}
# POST /api/export/{format} -> File (csv/pdf)
# POST /api/catalog/filter/reset -> FullResults
```

### 6. Web Frontend (TypeScript/React)

前端元件結構。

```typescript
// types.ts

export interface BaselineSpec {
  analyte: string;
  species: string;
  minimumSlope: number;
  lod: number;
  maxConcentration: number;
  reportableRange: [number, number];
  minTaePercent: number;
  opticalResolution: number;
  curveModel: 'linear' | 'quadratic' | 'logarithmic';
  flagLowSlope: boolean;
}

export interface CurveFitResult {
  model: string;
  coefficients: number[];
  rSquared: number;
}

export interface ComparisonTable {
  columns: string[];
  rows: Record<string, Record<string, ComparisonRow>>;
  footnotes: string[];
  warnings: TaeWarning[];
}

export interface TaeWarning {
  analyte: string;
  baselineTae: number;
  referenceTae: number;
  difference: number;
  topInfluencingFactors: string[];
}

export interface FilterState {
  manufacturer: string | null;
  modelName: string | null;
  category: string | null;
  species: string | null;
  analyte: string | null;
  curveModel: string | null;
  sortBy: string | null;
  sortOrder: 'asc' | 'desc';
  searchText: string;
}

// Components hierarchy:
// App
// ├── BaselineCalculatorPage
// │   ├── OpticalResolutionInput
// │   ├── AnalyteSelector
// │   ├── SpeciesSelector
// │   ├── CalibrationParamsForm
// │   ├── BaselineResultTable
// │   └── LowSlopeWarning
// ├── CurveFittingPage
// │   ├── DataPointsInput
// │   ├── ModelComparisonChart
// │   ├── CurveFitResultsTable
// │   └── PiecewiseModelSuggestion
// ├── UncertaintyAnalysisPage
// │   ├── FactorInputsForm
// │   ├── SensitivityTable
// │   └── UncertaintyBudgetSummary
// ├── ComparisonPage
// │   ├── AnalyzerSelector (multi-select, max 10)
// │   ├── ComparisonResultTable
// │   ├── TaeWarningIndicators
// │   ├── FootnoteSection
// │   └── ExportControls (CSV/PDF)
// ├── CatalogBrowserPage
// │   ├── FilterPanel
// │   │   ├── ManufacturerFilter
// │   │   ├── SpeciesFilter
// │   │   ├── AnalyteSearchBox
// │   │   ├── CategoryFilter
// │   │   └── ResetButton
// │   ├── SortableDataTable
// │   └── EmptyStateMessage
// └── DataEntryPage
//     ├── AnalyzerSpecForm
//     ├── LiteratureEntryForm
//     └── ValidationErrorDisplay
```

## Data Models

### Entity Relationship Diagram

```mermaid
erDiagram
    AnalyzerSpec ||--o{ AnalyteSpec : contains
    SpeciesReference ||--o{ AnalyteSpec : references
    LiteratureEntry }o--|| SpeciesReference : supplements

    AnalyzerSpec {
        int id PK
        string manufacturer
        string model_name
        string category
        float wavelength_nm
        float resolution_od
        float path_length_mm
        date publication_date
    }

    AnalyteSpec {
        int id PK
        int analyzer_id FK
        string analyte_name
        string species
        float tae_percent
        float lod
        float loq
        float reportable_range_low
        float reportable_range_high
        float cv_percent
        string data_source
        string uncertainty_note
    }

    SpeciesReference {
        int id PK
        string analyte_name
        string species
        float reference_interval_low
        float reference_interval_high
        float cutoff_value
        float clinical_range_low
        float clinical_range_high
        string unit
        bool requires_species_specific_cal
    }

    LiteratureEntry {
        int id PK
        string analyte_name
        string species
        float measured_value_low
        float measured_value_high
        string unit
        string authors
        string title
        string journal
        int year
        string volume
        string pages
        string doi
        int sample_size
        json breed_composition
        float age_range_min
        float age_range_max
        string age_unit
        json sex_distribution
        string source_type
    }
```

### Key Computation Data Flows

| Input | Computation | Output |
|-------|-------------|--------|
| Optical_Resolution + discrimination threshold | `Optical_Resolution / threshold` | Minimum_Slope |
| Optical_Resolution + slope + intercept | Inverse calibration at min OD | LoD (concentration) |
| Concentration-OD data points | scipy.optimize.curve_fit | CurveFitResult (model, R², coefficients) |
| All factor inputs + calibration params | RSS of individual uncertainties | UncertaintyBudget |
| Temperature range + calibration | dOD/dT × ΔT → ΔC | Temperature contribution % |
| Path length + ε + C | Beer-Lambert: A = ε×l×C | Expected OD |
| Species clinical range | 0.5× lower ... 2.0× upper | Reportable_Range |

### Validation Rules Summary

| Field | Constraint |
|-------|-----------|
| optical_resolution | 0.001 ≤ x ≤ 0.1 OD |
| manufacturer / model_name | max 100 characters |
| concentration data points | min 4 distinct levels |
| R² threshold for model selection | ≥ 0.995 |
| Piecewise segments | max 4 |
| Comparison models | 2–10 selections |
| Literature sample size | ≥ 10 subjects |
| Minimum_Slope flag threshold | < 0.001 OD/unit |
| Species range divergence flag | ≥ 3.0× factor vs other species |
| Literature overlap threshold | < 50% triggers Uncertainty_Note |

