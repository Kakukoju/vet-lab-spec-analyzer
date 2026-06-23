/**
 * Axios-based API client for the Vet Lab Spec Analyzer backend.
 * All endpoints proxy through Vite dev server (/api → localhost:8000).
 */

import axios from 'axios';
import type {
  AnalyzerSpec,
  AnalyzerSpecCreateRequest,
  BaselineRequest,
  BaselineSpec,
  ComparisonRequest,
  ComparisonTable,
  CurveFitRequest,
  CurveFitRecommendResponse,
  CurveFitResult,
  ExportRequest,
  FilterResult,
  FilterState,
  LiteratureEntry,
  LiteratureEntryCreateRequest,
  SpeciesReference,
  UncertaintyBudget,
  UncertaintyRequest,
} from '../types';

// =============================================================================
// Axios Instance
// =============================================================================

const api = axios.create({
  baseURL: '',
  headers: {
    'Content-Type': 'application/json',
  },
});

// =============================================================================
// Baseline Computation (Requirement 1)
// =============================================================================

export async function computeBaseline(request: BaselineRequest): Promise<BaselineSpec> {
  const { data } = await api.post<BaselineSpec>('/api/baseline/compute', request);
  return data;
}

// =============================================================================
// Curve Fitting (Requirement 2)
// =============================================================================

export async function fitCurves(request: CurveFitRequest): Promise<CurveFitResult[]> {
  const { data } = await api.post<CurveFitResult[]>('/api/curve-fit', request);
  return data;
}

export async function recommendModel(request: CurveFitRequest): Promise<CurveFitRecommendResponse> {
  const { data } = await api.post<CurveFitRecommendResponse>('/api/curve-fit/recommend', request);
  return data;
}

// =============================================================================
// Uncertainty Analysis (Requirement 3)
// =============================================================================

export async function computeUncertainty(request: UncertaintyRequest): Promise<UncertaintyBudget> {
  const { data } = await api.post<UncertaintyBudget>('/api/uncertainty/compute', request);
  return data;
}

// =============================================================================
// Comparison Engine (Requirements 5, 7)
// =============================================================================

export async function compareAnalyzers(request: ComparisonRequest): Promise<ComparisonTable> {
  const { data } = await api.post<ComparisonTable>('/api/comparison/compare', request);
  return data;
}

// =============================================================================
// Export (Requirement 7)
// =============================================================================

export async function exportComparison(format: string, request: ExportRequest): Promise<Blob> {
  const response = await api.post(`/api/export/${format}`, request, {
    responseType: 'blob',
  });
  return response.data;
}

// =============================================================================
// Catalog - Analyzers (Requirements 4, 5)
// =============================================================================

export async function getAnalyzers(): Promise<AnalyzerSpec[]> {
  const { data } = await api.get<AnalyzerSpec[]>('/api/catalog/analyzers');
  return data;
}

export async function createAnalyzer(payload: AnalyzerSpecCreateRequest): Promise<AnalyzerSpec> {
  const { data } = await api.post<AnalyzerSpec>('/api/catalog/analyzers', payload);
  return data;
}

// =============================================================================
// Catalog - Literature (Requirement 6)
// =============================================================================

export async function createLiterature(payload: LiteratureEntryCreateRequest): Promise<LiteratureEntry> {
  const { data } = await api.post<LiteratureEntry>('/api/catalog/literature', payload);
  return data;
}

// =============================================================================
// Catalog - Filter & Search (Requirement 8)
// =============================================================================

export async function filterCatalog(criteria: FilterState): Promise<FilterResult> {
  const payload = {
    manufacturer: criteria.manufacturer,
    model_name: criteria.modelName,
    category: criteria.category,
    species: criteria.species,
    analyte: criteria.analyte,
    curve_model: criteria.curveModel,
    sort_by: criteria.sortBy,
    sort_order: criteria.sortOrder,
    search_text: criteria.searchText || null,
  };
  const { data } = await api.post<FilterResult>('/api/catalog/filter', payload);
  return data;
}

export async function resetFilters(): Promise<FilterResult> {
  const { data } = await api.post<FilterResult>('/api/catalog/filter/reset');
  return data;
}

// =============================================================================
// Catalog - Species References (Requirement 4)
// =============================================================================

export async function getSpeciesReferences(
  species: string,
  analyte?: string,
): Promise<SpeciesReference | SpeciesReference[]> {
  const params: Record<string, string> = { species };
  if (analyte) {
    params.analyte = analyte;
  }
  const { data } = await api.get<SpeciesReference | SpeciesReference[]>(
    '/api/catalog/species-references',
    { params },
  );
  return data;
}

// =============================================================================
// Catalog - Analytes by Species (Requirement 4)
// =============================================================================

export async function getAnalytesBySpecies(species: string): Promise<SpeciesReference[]> {
  const { data } = await api.get<SpeciesReference[]>('/api/catalog/analytes', {
    params: { species },
  });
  return data;
}

export default api;
