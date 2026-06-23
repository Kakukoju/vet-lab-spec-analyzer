# Implementation Plan: Vet Lab Spec Analyzer

## Overview

Implementation follows a bottom-up approach: data layer first (SQLAlchemy models + SQLite), then core computation modules (BaselineCalculator, UncertaintyAnalyzer), then comparison engine, then API layer (FastAPI), and finally the React frontend. Each step builds on the previous, ensuring no orphaned code.

## Tasks

- [ ] 1. Set up project structure and dependencies
  - [ ] 1.1 Create project directory structure and configuration files
    - Create `backend/` with subfolders: `models/`, `services/`, `api/`, `tests/`
    - Create `frontend/` with React/TypeScript scaffolding (Vite + React)
    - Add `backend/requirements.txt` with: fastapi, uvicorn, sqlalchemy, numpy, scipy, pydantic, reportlab, python-multipart
    - Add `frontend/package.json` with: react, react-dom, typescript, axios, @tanstack/react-table
    - Create `backend/config.py` for app settings (DB path, defaults)
    - _Requirements: All (project foundation)_

  - [ ] 1.2 Define SQLAlchemy ORM models and database initialization
    - Create `backend/models/database.py` with engine, session, and Base
    - Create `backend/models/analyzer_spec.py` with `AnalyzerSpec` model (manufacturer max 100 chars, model_name max 100 chars, category enum, wavelength_nm, resolution_od, path_length_mm, publication_date)
    - Create `backend/models/analyte_spec.py` with `AnalyteSpec` model (FK to AnalyzerSpec, analyte_name, species, tae_percent, lod, loq, reportable_range_low/high, cv_percent, data_source, uncertainty_note)
    - Create `backend/models/species_reference.py` with `SpeciesReference` model (analyte_name, species enum, reference_interval_low/high, cutoff_value, clinical_range_low/high, unit, requires_species_specific_cal)
    - Create `backend/models/literature_entry.py` with `LiteratureEntry` model (all citation fields, sample_size >= 10, breed_composition JSON, age_range, sex_distribution JSON, source_type)
    - Create `backend/models/__init__.py` exporting all models
    - Add DB initialization script to create tables
    - _Requirements: R4.1, R4.3, R5.1, R6.1, R6.2, R6.5_

  - [ ]* 1.3 Write unit tests for database models
    - Test model instantiation and field constraints
    - Test relationship between AnalyzerSpec and AnalyteSpec
    - Test JSON field serialization for breed_composition and sex_distribution
    - _Requirements: R4.1, R5.1, R6.1_

- [ ] 2. Implement Spec_Catalog data access layer
  - [ ] 2.1 Implement Spec_Catalog service for species reference data
    - Create `backend/services/spec_catalog.py`
    - Implement `get_species_reference(species, analyte)` returning reference interval and clinical range
    - Implement `list_analytes_by_species(species)` returning all available analytes for a species
    - Implement flag logic: if upper bound differs by factor ≥ 3.0 from other species, set `requires_species_specific_cal = True`
    - Handle missing data: return unavailability status if reference data is missing for a species-analyte combo
    - _Requirements: R4.1, R4.2, R4.3, R4.4, R4.5, R4.6_

  - [ ] 2.2 Implement Spec_Catalog service for analyzer specifications
    - Implement `add_analyzer_spec(data)` with validation: must include at least one analyte with TAE, LoD, Reportable_Range
    - Implement `get_analyzer_specs()` returning all stored analyzer specs
    - Implement validation rejection with error messages for missing required fields
    - Support at minimum IDEXX, Heska, Abaxis/Zoetis, Sysmex, Horiba manufacturers
    - _Requirements: R5.1, R5.2, R5.3, R5.4_

  - [ ] 2.3 Implement Spec_Catalog service for literature entries
    - Implement `add_literature_entry(data)` with mandatory field validation (analyte, species, value/range, unit, citation)
    - Implement duplicate detection: reject if same analyte + species + citation exists
    - Implement source type distinction (always "literature" for this method)
    - Implement overlap check: if literature range overlaps < 50% with manufacturer range, attach Uncertainty_Note
    - Validate sample_size >= 10
    - _Requirements: R6.1, R6.2, R6.3, R6.4, R6.5, R6.6, R6.7_

  - [ ] 2.4 Implement filtering and search functionality
    - Implement `filter_records(criteria)` supporting AND logic across: manufacturer, model, category, species, analyte, curve_model
    - Implement case-insensitive substring search on analyte name (min 1 character)
    - Implement sorting by any numeric metric column (asc/desc)
    - Implement `reset_filters()` returning full unfiltered dataset
    - Ensure filter response within 2 seconds
    - Return informative message when filter yields empty results, indicating which criteria matched zero records
    - _Requirements: R8.1, R8.2, R8.3, R8.4, R8.5, R8.6_

  - [ ]* 2.5 Write unit tests for Spec_Catalog service
    - Test species reference CRUD and missing data handling
    - Test analyzer spec validation (accept/reject cases)
    - Test literature entry validation, duplicate detection, and overlap logic
    - Test filter AND logic, substring search, sorting, and reset
    - _Requirements: R4, R5, R6, R8_

- [ ] 3. Implement Baseline_Calculator computation engine
  - [ ] 3.1 Implement core baseline computation functions
    - Create `backend/services/baseline_calculator.py`
    - Implement `compute_minimum_slope(optical_resolution, discrimination_threshold)` → Optical_Resolution / threshold
    - Implement `compute_concentration_increment(optical_resolution, slope)` → Optical_Resolution / Slope
    - Implement `compute_baseline(optical_resolution, calibration_params, species, analyte, clinical_range)` returning full BaselineSpec
    - Compute LoD from min OD using inverse calibration
    - Compute max concentration from max OD
    - Compute Reportable_Range: 0.5× lower bound to 2.0× upper bound of clinical range
    - Compute min TAE at given resolution
    - Flag if Minimum_Slope < 0.001 OD/unit
    - Input validation: reject optical_resolution outside [0.001, 0.1] or non-positive values with error message
    - Round concentration values to 4 significant figures
    - _Requirements: R1.1, R1.2, R1.3, R1.4, R1.5, R1.6, R1.7, R4.2, R4.4_

  - [ ] 3.2 Implement curve fitting and model recommendation
    - Implement `fit_curve(concentrations, od_values, model)` using scipy.optimize.curve_fit for Linear, Quadratic, Logarithmic models
    - Implement `fit_all_models(concentrations, od_values)` fitting all three models, computing R² for each
    - Implement `recommend_model(fit_results, threshold=0.995)` selecting fewest-parameter model with R² >= 0.995 (preference: Linear > Logarithmic > Quadratic)
    - Implement `compute_effective_slope(params, concentration)` computing first derivative dOD/dC at given concentration for non-linear models
    - Implement `identify_linear_range(concentrations, od_values, optical_resolution)` finding range where deviation from linear is within optical resolution
    - Implement `suggest_piecewise_model(concentrations, od_values, max_segments=4)` when no single model achieves threshold
    - Validate minimum 4 distinct concentration-OD data points; reject with error if fewer
    - _Requirements: R2.1, R2.2, R2.3, R2.4, R2.5, R2.6, R2.7_

  - [ ]* 3.3 Write unit tests for Baseline_Calculator
    - Test minimum slope calculation with known values
    - Test concentration increment formula
    - Test input validation (out-of-range optical_resolution)
    - Test low slope flagging (< 0.001)
    - Test curve fitting with synthetic linear/quadratic/log data
    - Test model recommendation preference order
    - Test piecewise suggestion when R² < 0.995
    - Test rejection of fewer than 4 data points
    - _Requirements: R1, R2_

- [ ] 4. Implement Uncertainty Analyzer
  - [ ] 4.1 Implement influence factor computation
    - Create `backend/services/uncertainty_analyzer.py`
    - Implement `compute_temperature_drift(temp_range, analyte, calibration_params)` → (OD_drift_per_degree, concentration_error_percent)
    - Implement `apply_beer_lambert(path_length_mm, extinction_coeff, concentration)` → expected OD (A = ε × l × C)
    - Implement `compute_reagent_drift(stability_days, drift_rate_per_day)` → max OD drift and additional TAE contribution in percentage points
    - Implement individual contribution calculation for wavelength_selection and matrix_effects
    - Express each factor's contribution as percentage of total combined uncertainty
    - _Requirements: R3.1, R3.2, R3.3, R3.5_

  - [ ] 4.2 Implement combined uncertainty budget and sensitivity analysis
    - Implement `compute_combined_uncertainty(factor_inputs, analyte, calibration_params)` using RSS combination
    - Express total uncertainty as percentage of measured concentration
    - Handle missing data: exclude incomplete factors, include them in output with "missing_data" status, display warning
    - Implement `generate_sensitivity_table(budget)` with columns: factor name, individual uncertainty %, rank order, most affected concentration range
    - _Requirements: R3.1, R3.4, R3.6, R3.7_

  - [ ]* 4.3 Write unit tests for Uncertainty Analyzer
    - Test temperature drift calculation with known coefficients
    - Test Beer-Lambert law computation
    - Test reagent drift estimation
    - Test RSS combination of multiple factors
    - Test handling of missing factor data (exclusion + warning)
    - Test sensitivity table generation and ranking
    - _Requirements: R3_

- [ ] 5. Checkpoint - Ensure all backend computation tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [ ] 6. Implement Comparison Engine
  - [ ] 6.1 Implement cross-model comparison logic
    - Create `backend/services/comparison_engine.py`
    - Implement `compare_analyzers(model_ids, species, analytes, include_baseline, baseline_spec)` generating side-by-side table (max 10 models)
    - Implement `find_shared_analytes(model_ids)` returning common analytes across selected models
    - Handle no shared analytes: return message listing available analytes per model
    - Include Baseline_Spec as column when available
    - Implement `check_tae_exceedance(baseline_tae, reference_tae, analyte, influencing_factors)` flagging analytes where user TAE exceeds reference, showing numeric difference and top contributing factors
    - _Requirements: R5.5, R5.6, R5.7, R5.8_

  - [ ] 6.2 Implement table formatting and export
    - Implement tabular output with columns: analyte, species, Curve_Model, Minimum_Slope, LoD, LoQ, Reportable_Range, TAE, CV_Percent, Data_Source
    - Implement footnote section with all Data_Source citations
    - Implement Uncertainty_Note display with superscript numeric indicators mapping to footnotes
    - Implement `export_table(table, options)` for CSV format (using Python csv module)
    - Implement `export_table(table, options)` for PDF format (using ReportLab)
    - Include citations, uncertainty notes, and computation params in exports
    - Handle empty results: display "no matching data" message, no empty table
    - Handle export failure: return error with failure reason, retain current state
    - _Requirements: R7.1, R7.2, R7.3, R7.4, R7.5, R7.6, R7.7_

  - [ ]* 6.3 Write unit tests for Comparison Engine
    - Test comparison with shared analytes
    - Test comparison with no shared analytes (empty result handling)
    - Test TAE exceedance flagging logic
    - Test CSV export content and format
    - Test PDF export generation
    - Test empty result handling
    - _Requirements: R5.5, R5.6, R5.7, R5.8, R7_

- [ ] 7. Implement FastAPI routes and validation
  - [ ] 7.1 Implement baseline and curve-fitting API endpoints
    - Create `backend/api/routes.py` with FastAPI app setup
    - Implement `POST /api/baseline/compute` with Pydantic validation (optical_resolution: 0.001–0.1, species enum, analyte required)
    - Implement `POST /api/curve-fit` accepting concentrations + od_values arrays (min length 4)
    - Implement `POST /api/curve-fit/recommend` returning recommended model
    - Wire endpoints to BaselineCalculator service
    - Return appropriate HTTP error codes for validation failures
    - _Requirements: R1, R2_

  - [ ] 7.2 Implement uncertainty and comparison API endpoints
    - Implement `POST /api/uncertainty/compute` accepting factor inputs and calibration params
    - Implement `POST /api/comparison/compare` with model_ids (2–10), optional species/analyte filters
    - Implement `POST /api/export/{format}` returning CSV or PDF file response
    - Wire endpoints to UncertaintyAnalyzer and ComparisonEngine services
    - _Requirements: R3, R5.5, R7.4_

  - [ ] 7.3 Implement catalog and filter API endpoints
    - Implement `GET /api/catalog/analytes?species={species}` returning species-filtered analytes
    - Implement `GET /api/catalog/analyzers` returning all analyzer specs
    - Implement `POST /api/catalog/analyzers` with validation (at least one analyte with TAE, LoD, range)
    - Implement `POST /api/catalog/literature` with mandatory field validation and duplicate check
    - Implement `POST /api/catalog/filter` with AND-logic multi-criteria filtering
    - Implement `POST /api/catalog/filter/reset` clearing all filters
    - Implement `GET /api/catalog/species-references` with query params
    - _Requirements: R4, R5.1, R5.2, R5.3, R6, R8_

  - [ ]* 7.4 Write integration tests for API endpoints
    - Test baseline compute endpoint with valid/invalid inputs
    - Test curve-fit endpoint with varying data point counts
    - Test comparison endpoint with 2–10 model selections
    - Test catalog CRUD operations through API
    - Test filter endpoint with multiple criteria combinations
    - Test export endpoint for both CSV and PDF formats
    - _Requirements: R1–R8_

- [ ] 8. Checkpoint - Ensure all backend tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [ ] 9. Implement React frontend
  - [ ] 9.1 Set up frontend foundation and shared components
    - Create `frontend/src/types.ts` with all TypeScript interfaces (BaselineSpec, CurveFitResult, ComparisonTable, FilterState, TaeWarning)
    - Create `frontend/src/api/client.ts` with axios instance and API call functions for all endpoints
    - Create shared UI components: `LoadingSpinner`, `ErrorMessage`, `EmptyState`, `SortableTable`
    - Set up React Router with routes for each page
    - _Requirements: All (frontend foundation)_

  - [ ] 9.2 Implement Baseline Calculator page
    - Create `BaselineCalculatorPage` component with form inputs: OpticalResolutionInput (0.001–0.1 range), AnalyteSelector, SpeciesSelector
    - Create `CalibrationParamsForm` for slope/intercept/model input
    - Create `BaselineResultTable` displaying computed BaselineSpec results
    - Create `LowSlopeWarning` component shown when flagLowSlope is true
    - Wire form submission to `POST /api/baseline/compute`
    - Display validation errors from API
    - _Requirements: R1.1, R1.2, R1.3, R1.5, R1.6, R1.7_

  - [ ] 9.3 Implement Curve Fitting page
    - Create `CurveFittingPage` with `DataPointsInput` for entering concentration-OD pairs (min 4)
    - Create `CurveFitResultsTable` showing R² for each model
    - Create `ModelComparisonChart` visualizing fitted curves
    - Create `PiecewiseModelSuggestion` shown when no model achieves R² >= 0.995
    - Display effective slope at min/max concentration for non-linear models
    - Show linear range identification results
    - _Requirements: R2.1, R2.2, R2.3, R2.4, R2.5, R2.6, R2.7_

  - [ ] 9.4 Implement Uncertainty Analysis page
    - Create `UncertaintyAnalysisPage` with `FactorInputsForm` for each influencing factor (wavelength, path length, temperature, reagent stability, matrix effects)
    - Create `SensitivityTable` displaying ranked factors with columns: factor, uncertainty %, rank, affected range
    - Create `UncertaintyBudgetSummary` showing combined RSS uncertainty and excluded factors with warnings
    - _Requirements: R3.1, R3.2, R3.3, R3.4, R3.5, R3.6, R3.7_

  - [ ] 9.5 Implement Comparison page
    - Create `ComparisonPage` with `AnalyzerSelector` (multi-select, max 10 models)
    - Create `ComparisonResultTable` with all required columns (analyte, species, model, slope, LoD, LoQ, range, TAE, CV%, source)
    - Create `TaeWarningIndicators` with visual markers and numeric difference display
    - Create `FootnoteSection` with numbered citations and uncertainty notes (superscript indicators)
    - Create `ExportControls` with CSV and PDF export buttons
    - Handle no shared analytes case with informative message
    - _Requirements: R5.5, R5.6, R5.7, R5.8, R7.1, R7.2, R7.3, R7.4, R7.5, R7.6_

  - [ ] 9.6 Implement Catalog Browser and Data Entry pages
    - Create `CatalogBrowserPage` with `FilterPanel` (ManufacturerFilter, SpeciesFilter, AnalyteSearchBox, CategoryFilter, CurveModelFilter)
    - Create `ResetButton` to clear all filters and search text
    - Create `SortableDataTable` with clickable column headers for numeric sorting
    - Create `EmptyStateMessage` displayed when filters return no results (indicating which criteria matched zero)
    - Create `DataEntryPage` with `AnalyzerSpecForm` and `LiteratureEntryForm`
    - Create `ValidationErrorDisplay` showing specific missing field errors
    - _Requirements: R5.1, R5.2, R5.3, R6.1, R6.6, R8.1, R8.2, R8.3, R8.4, R8.5, R8.6_

  - [ ]* 9.7 Write frontend component tests
    - Test form validation in BaselineCalculatorPage
    - Test filter interactions in CatalogBrowserPage
    - Test export button behavior
    - Test empty state rendering
    - Test error message display
    - _Requirements: R1.7, R7.6, R7.7, R8.4, R8.6_

- [ ] 10. Seed initial data
  - [ ] 10.1 Create seed data for species references and manufacturer specs
    - Create `backend/seed_data.py` script
    - Populate SpeciesReference table with all 20 analytes × 4 species (Dog, Cat, Horse, Avian) reference intervals, cutoff values, and clinical ranges
    - Populate AnalyzerSpec records for IDEXX, Heska, Abaxis/Zoetis, Sysmex, Horiba with representative analyte specs
    - Run species-specific calibration flag computation (3.0× divergence check)
    - _Requirements: R4.1, R4.3, R4.5, R5.1, R5.4_

- [ ] 11. Final checkpoint - Ensure all tests pass and application runs end-to-end
  - Ensure all tests pass, ask the user if questions arise.

## Notes

- Tasks marked with `*` are optional and can be skipped for faster MVP
- Each task references specific requirements for traceability
- Checkpoints ensure incremental validation
- Backend computation tests validate correctness of scientific formulas
- Unit tests validate specific examples and edge cases
- The design specifies Python 3.11+ for backend and TypeScript/React for frontend
- SQLite is used as the database (no external DB server needed)
- NumPy and SciPy handle all numerical computation (curve fitting, matrix operations)
- ReportLab is used for PDF export generation

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1"] },
    { "id": 1, "tasks": ["1.2"] },
    { "id": 2, "tasks": ["1.3", "2.1", "2.2", "2.3"] },
    { "id": 3, "tasks": ["2.4", "2.5"] },
    { "id": 4, "tasks": ["3.1", "4.1"] },
    { "id": 5, "tasks": ["3.2", "4.2"] },
    { "id": 6, "tasks": ["3.3", "4.3", "6.1"] },
    { "id": 7, "tasks": ["6.2"] },
    { "id": 8, "tasks": ["6.3", "7.1", "7.2", "7.3"] },
    { "id": 9, "tasks": ["7.4", "9.1"] },
    { "id": 10, "tasks": ["9.2", "9.3", "9.4"] },
    { "id": 11, "tasks": ["9.5", "9.6"] },
    { "id": 12, "tasks": ["9.7", "10.1"] }
  ]
}
```
