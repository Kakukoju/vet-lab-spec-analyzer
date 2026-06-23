/**
 * TypeScript interfaces for the Vet Lab Spec Analyzer frontend.
 * Mirrors backend Pydantic response models.
 */

// =============================================================================
// Enums
// =============================================================================

export type CurveModel = 'linear' | 'quadratic' | 'logarithmic';
export type Species = 'Dog' | 'Cat' | 'Horse' | 'Avian';
export type AnalyzerCategory = 'biochemistry' | 'immunology' | 'hematology';
export type DataSource = 'manufacturer' | 'literature';
export type SortOrder = 'asc' | 'desc';
export type ExportFormat = 'csv' | 'pdf';
export type InfluencingFactorType =
  | 'wavelength_selection'
  | 'optical_path_length'
  | 'temperature_variation'
  | 'reagent_stability'
  | 'matrix_effects';

// =============================================================================
// Baseline Computation
// =============================================================================

export interface BaselineRequest {
  optical_resolution: number;
  analyte: string;
  species: Species;
  calibration_slope: number;
  calibration_intercept: number;
  calibration_quadratic_coefficient?: number | null;
  curve_model: CurveModel;
  clinical_range_low: number;
  clinical_range_high: number;
}

export interface BaselineSpec {
  analyte: string;
  species: string;
  minimum_slope: number;
  lod: number;
  max_concentration: number;
  reportable_range: [number, number];
  min_tae_percent: number;
  optical_resolution: number;
  curve_model: CurveModel;
  flag_low_slope: boolean;
}

// =============================================================================
// Curve Fitting
// =============================================================================

export interface CurveFitRequest {
  analyte: string;
  species: string;
  concentrations: number[];
  od_values: number[];
}

export interface CurveFitResult {
  model: string;
  coefficients: number[];
  r_squared: number;
  residuals: number[];
}

export interface CurveFitRecommendResponse {
  recommended: CurveFitResult | null;
  all_results: CurveFitResult[];
  message: string;
}

// =============================================================================
// Uncertainty Analysis
// =============================================================================

export interface FactorInput {
  factor: InfluencingFactorType;
  value: number | null;
  unit: string;
  additional_params: Record<string, number | string>;
}

export interface UncertaintyRequest {
  analyte: string;
  species: string;
  factors: FactorInput[];
  calibration_params: {
    model: CurveModel;
    coefficients: number[];
  };
}

export interface FactorContribution {
  factor: InfluencingFactorType;
  uncertainty_percent: number;
  rank: number;
  most_affected_range: [number, number];
  status: 'computed' | 'missing_data';
}

export interface UncertaintyBudget {
  factors: FactorContribution[];
  combined_uncertainty_percent: number;
  excluded_factors: InfluencingFactorType[];
  warnings: string[];
}

// =============================================================================
// Comparison Engine
// =============================================================================

export interface ComparisonRequest {
  model_ids: number[];
  species?: string | null;
  analytes?: string[] | null;
  include_baseline: boolean;
  baseline_spec?: Record<string, unknown> | null;
}

export interface ComparisonRow {
  analyte: string;
  species: string;
  curve_model: string;
  minimum_slope: number | null;
  lod: number | null;
  loq: number | null;
  reportable_range: [number, number] | null;
  tae_percent: number | null;
  cv_percent: number | null;
  data_source: string;
  uncertainty_notes: string[];
}

export interface TaeWarning {
  analyte: string;
  baseline_tae: number;
  reference_tae: number;
  difference: number;
  top_influencing_factors: string[];
}

export interface ComparisonTable {
  columns: string[];
  rows: Record<string, Record<string, ComparisonRow>>;
  footnotes: string[];
  warnings: TaeWarning[];
}

// =============================================================================
// Export
// =============================================================================

export interface ExportRequest {
  model_ids: number[];
  format: ExportFormat;
  include_citations: boolean;
  include_uncertainty_notes: boolean;
  include_computation_params: boolean;
  species?: string | null;
  analytes?: string[] | null;
  include_baseline: boolean;
  baseline_spec?: Record<string, unknown> | null;
  computation_params?: Record<string, unknown> | null;
}

// =============================================================================
// Catalog - Analyzer Specs
// =============================================================================

export interface AnalyteSpec {
  id: number;
  analyzer_id: number;
  analyte_name: string;
  species: string;
  tae_percent: number;
  lod: number;
  loq: number | null;
  reportable_range_low: number;
  reportable_range_high: number;
  cv_percent: number | null;
  data_source: DataSource;
  uncertainty_note: string | null;
}

export interface AnalyzerSpec {
  id: number;
  manufacturer: string;
  model_name: string;
  category: AnalyzerCategory;
  wavelength_nm: number;
  resolution_od: number;
  path_length_mm: number;
  publication_date: string;
  analyte_specs: AnalyteSpec[];
}

export interface AnalyzerSpecCreateRequest {
  manufacturer: string;
  model_name: string;
  category: AnalyzerCategory;
  wavelength_nm: number;
  resolution_od: number;
  path_length_mm: number;
  publication_date: string;
  analyte_specs: Omit<AnalyteSpec, 'id' | 'analyzer_id'>[];
}

// =============================================================================
// Catalog - Species References
// =============================================================================

export interface SpeciesReference {
  available: boolean;
  analyte_name: string;
  species: string;
  reference_interval_low: number;
  reference_interval_high: number;
  cutoff_value: number | null;
  clinical_range_low: number;
  clinical_range_high: number;
  unit: string;
  requires_species_specific_cal: boolean;
  clinical_tea_goal: number | null;
  tea_source: string | null;
  optimal_wavelength_nm: number | null;
  message?: string | null;
}

// =============================================================================
// Catalog - Literature Entries
// =============================================================================

export interface LiteratureEntry {
  id: number;
  analyte_name: string;
  species: string;
  measured_value_low: number | null;
  measured_value_high: number | null;
  unit: string;
  authors: string;
  title: string;
  journal: string;
  year: number;
  volume: string | null;
  pages: string | null;
  doi: string | null;
  sample_size: number;
  breed_composition: Record<string, number> | null;
  age_range_min: number;
  age_range_max: number;
  age_unit: string;
  sex_distribution: Record<string, number> | null;
  source_type: string;
}

export interface LiteratureEntryCreateRequest {
  analyte_name: string;
  species: string;
  measured_value_low?: number | null;
  measured_value_high?: number | null;
  unit: string;
  authors: string;
  title: string;
  journal: string;
  year: number;
  volume?: string | null;
  pages?: string | null;
  doi?: string | null;
  sample_size: number;
  breed_composition?: Record<string, number> | null;
  age_range_min?: number;
  age_range_max?: number;
  age_unit?: string;
  sex_distribution?: Record<string, number> | null;
}

// =============================================================================
// Catalog - Filter & Search
// =============================================================================

export interface FilterState {
  manufacturer: string | null;
  modelName: string | null;
  category: string | null;
  species: string | null;
  analyte: string | null;
  curveModel: string | null;
  sortBy: string | null;
  sortOrder: SortOrder;
  searchText: string;
}

export interface FilteredRecord {
  analyte_spec_id: number;
  analyzer_id: number;
  manufacturer: string;
  model_name: string;
  category: string;
  analyte_name: string;
  species: string;
  tae_percent: number;
  lod: number;
  loq: number | null;
  reportable_range_low: number;
  reportable_range_high: number;
  cv_percent: number | null;
  data_source: string;
  uncertainty_note: string | null;
}

export interface FilterResult {
  records: FilteredRecord[];
  total_count: number;
  empty_message: string | null;
}
