/**
 * Catalog Browser page — filter and search analyzer specs and analyte data.
 * Covers Requirements: R5.1, R5.2, R5.3, R8.1, R8.2, R8.3, R8.4, R8.5, R8.6
 */
import { useState, useCallback, useEffect } from 'react';
import { filterCatalog, resetFilters, getAnalytesBySpecies } from '../api/client';
import { LoadingSpinner, ErrorMessage, EmptyState, SortableTable } from '../components/shared';
import type { ColumnDef } from '../components/shared';
import type { FilterState, FilteredRecord, SortOrder, SpeciesReference } from '../types';

// =============================================================================
// Constants
// =============================================================================

const SPECIES_OPTIONS = ['All', 'Dog', 'Cat', 'Horse', 'Avian'] as const;
const CATEGORY_OPTIONS = ['All', 'biochemistry', 'immunology', 'hematology'] as const;
const CURVE_MODEL_OPTIONS = ['All', 'manufacturer', 'literature'] as const;

const DEFAULT_FILTER_STATE: FilterState = {
  manufacturer: null,
  modelName: null,
  category: null,
  species: null,
  analyte: null,
  curveModel: null,
  sortBy: null,
  sortOrder: 'asc',
  searchText: '',
};

// =============================================================================
// Sub-components
// =============================================================================

interface FilterPanelProps {
  filters: FilterState;
  onFilterChange: (filters: FilterState) => void;
  onReset: () => void;
}

/** Filter panel with manufacturer, species, analyte, category, and curve model filters. */
function FilterPanel({ filters, onFilterChange, onReset }: FilterPanelProps) {
  const updateFilter = (key: keyof FilterState, value: string | null) => {
    onFilterChange({ ...filters, [key]: value });
  };

  return (
    <section
      className="catalog-filter-panel"
      aria-label="Catalog filters"
    >
      <div className="catalog-filter-panel__header">
        <span className="catalog-filter-panel__badge">Filters</span>
      </div>

      {/* Manufacturer text input */}
      <ManufacturerFilter
        value={filters.manufacturer || ''}
        onChange={(val) => updateFilter('manufacturer', val || null)}
      />

      {/* Species dropdown */}
      <SpeciesFilter
        value={filters.species || 'All'}
        onChange={(val) => updateFilter('species', val === 'All' ? null : val)}
      />

      {/* Analyte search box */}
      <AnalyteSearchBox
        value={filters.analyte || ''}
        onChange={(val) => updateFilter('analyte', val || null)}
      />

      {/* Category dropdown */}
      <CategoryFilter
        value={filters.category || 'All'}
        onChange={(val) => updateFilter('category', val === 'All' ? null : val)}
      />

      {/* Curve Model dropdown */}
      <CurveModelFilter
        value={filters.curveModel || 'All'}
        onChange={(val) => updateFilter('curveModel', val === 'All' ? null : val)}
      />

      {/* Reset button */}
      <div className="catalog-filter-panel__actions">
        <ResetButton onClick={onReset} />
      </div>
    </section>
  );
}

interface ManufacturerFilterProps {
  value: string;
  onChange: (value: string) => void;
}

/** Text input for manufacturer substring match. */
function ManufacturerFilter({ value, onChange }: ManufacturerFilterProps) {
  return (
    <div className="form-field catalog-filter-field">
      <label htmlFor="filter-manufacturer">Manufacturer</label>
      <input
        className="catalog-filter-input"
        id="filter-manufacturer"
        type="text"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder="Search manufacturer..."
        aria-label="Filter by manufacturer name"
      />
    </div>
  );
}

interface SpeciesFilterProps {
  value: string;
  onChange: (value: string) => void;
}

/** Dropdown for species selection. */
function SpeciesFilter({ value, onChange }: SpeciesFilterProps) {
  return (
    <div className="form-field catalog-filter-field">
      <label htmlFor="filter-species">Species</label>
      <select
        className="catalog-filter-input"
        id="filter-species"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        aria-label="Filter by species"
      >
        {SPECIES_OPTIONS.map((sp) => (
          <option key={sp} value={sp}>
            {sp}
          </option>
        ))}
      </select>
    </div>
  );
}

interface AnalyteSearchBoxProps {
  value: string;
  onChange: (value: string) => void;
}

/** Text input for case-insensitive analyte substring search (min 1 char). */
function AnalyteSearchBox({ value, onChange }: AnalyteSearchBoxProps) {
  return (
    <div className="form-field catalog-filter-field">
      <label htmlFor="filter-analyte">Analyte</label>
      <input
        className="catalog-filter-input"
        id="filter-analyte"
        type="text"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder="Search analyte..."
        aria-label="Search by analyte name"
      />
    </div>
  );
}

interface CategoryFilterProps {
  value: string;
  onChange: (value: string) => void;
}

/** Dropdown for category selection. */
function CategoryFilter({ value, onChange }: CategoryFilterProps) {
  return (
    <div className="form-field catalog-filter-field">
      <label htmlFor="filter-category">Category</label>
      <select
        className="catalog-filter-input"
        id="filter-category"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        aria-label="Filter by category"
      >
        {CATEGORY_OPTIONS.map((cat) => (
          <option key={cat} value={cat}>
            {cat}
          </option>
        ))}
      </select>
    </div>
  );
}

interface CurveModelFilterProps {
  value: string;
  onChange: (value: string) => void;
}

/** Dropdown for curve model / data source filter. */
function CurveModelFilter({ value, onChange }: CurveModelFilterProps) {
  return (
    <div className="form-field catalog-filter-field">
      <label htmlFor="filter-curve-model">Data Source</label>
      <select
        className="catalog-filter-input"
        id="filter-curve-model"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        aria-label="Filter by data source"
      >
        {CURVE_MODEL_OPTIONS.map((cm) => (
          <option key={cm} value={cm}>
            {cm}
          </option>
        ))}
      </select>
    </div>
  );
}

interface ResetButtonProps {
  onClick: () => void;
}

/** Button to clear all filters and search text. */
function ResetButton({ onClick }: ResetButtonProps) {
  return (
    <button
      className="skyla-btn skyla-btn-secondary catalog-filter-reset"
      type="button"
      onClick={onClick}
      aria-label="Reset all filters"
    >
      Reset Filters
    </button>
  );
}

// =============================================================================
// Table Column Definitions
// =============================================================================

const catalogColumns: ColumnDef<FilteredRecord>[] = [
  {
    key: 'manufacturer',
    header: 'Manufacturer',
    sortable: true,
    accessor: (row) => row.manufacturer,
  },
  {
    key: 'model_name',
    header: 'Model',
    sortable: true,
    accessor: (row) => row.model_name,
  },
  {
    key: 'category',
    header: 'Category',
    sortable: true,
    accessor: (row) => row.category,
  },
  {
    key: 'analyte_name',
    header: 'Analyte',
    sortable: true,
    accessor: (row) => row.analyte_name,
  },
  {
    key: 'species',
    header: 'Species',
    sortable: true,
    accessor: (row) => row.species,
  },
  {
    key: 'tae_percent',
    header: 'TAE%',
    sortable: true,
    align: 'right',
    accessor: (row) => row.tae_percent,
    render: (row) => row.tae_percent.toFixed(2),
  },
  {
    key: 'lod',
    header: 'LoD',
    sortable: true,
    align: 'right',
    accessor: (row) => row.lod,
    render: (row) => row.lod.toFixed(3),
  },
  {
    key: 'loq',
    header: 'LoQ',
    sortable: true,
    align: 'right',
    accessor: (row) => row.loq,
    render: (row) => (row.loq != null ? row.loq.toFixed(3) : '—'),
  },
  {
    key: 'reportable_range_low',
    header: 'Range Low',
    sortable: true,
    align: 'right',
    accessor: (row) => row.reportable_range_low,
    render: (row) => row.reportable_range_low.toFixed(2),
  },
  {
    key: 'reportable_range_high',
    header: 'Range High',
    sortable: true,
    align: 'right',
    accessor: (row) => row.reportable_range_high,
    render: (row) => row.reportable_range_high.toFixed(2),
  },
  {
    key: 'cv_percent',
    header: 'CV%',
    sortable: true,
    align: 'right',
    accessor: (row) => row.cv_percent,
    render: (row) => (row.cv_percent != null ? row.cv_percent.toFixed(2) : '—'),
  },
  {
    key: 'data_source',
    header: 'Source',
    sortable: true,
    accessor: (row) => row.data_source,
  },
];

// =============================================================================
// Empty State Message
// =============================================================================

interface EmptyStateMessageProps {
  filters: FilterState;
  onReset: () => void;
}

/** Displays a message when filters return no results, indicating active criteria. */
function EmptyStateMessage({ filters, onReset }: EmptyStateMessageProps) {
  const activeCriteria: string[] = [];
  if (filters.manufacturer) activeCriteria.push(`Manufacturer: "${filters.manufacturer}"`);
  if (filters.species) activeCriteria.push(`Species: ${filters.species}`);
  if (filters.analyte) activeCriteria.push(`Analyte: "${filters.analyte}"`);
  if (filters.category) activeCriteria.push(`Category: ${filters.category}`);
  if (filters.curveModel) activeCriteria.push(`Data Source: ${filters.curveModel}`);

  const description = activeCriteria.length > 0
    ? `No records matched the following criteria: ${activeCriteria.join(', ')}. Try adjusting your filters.`
    : 'No records found in the catalog. Add analyzer specs or literature entries first.';

  return (
    <EmptyState
      message="No matching records"
      description={description}
      action={{ label: 'Reset Filters', onClick: onReset }}
    />
  );
}

// =============================================================================
// Main Page Component
// =============================================================================

export function CatalogBrowserPage() {
  const [filters, setFilters] = useState<FilterState>(DEFAULT_FILTER_STATE);
  const [records, setRecords] = useState<FilteredRecord[]>([]);
  const [totalCount, setTotalCount] = useState<number>(0);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [hasSearched, setHasSearched] = useState<boolean>(false);

  const fetchRecords = useCallback(async (criteria: FilterState) => {
    setLoading(true);
    setError(null);
    try {
      const result = await filterCatalog(criteria);
      setRecords(result.records);
      setTotalCount(result.total_count);
      setHasSearched(true);
    } catch (err: unknown) {
      if (err && typeof err === 'object' && 'response' in err) {
        const axiosErr = err as { response?: { data?: { detail?: string } } };
        setError(axiosErr.response?.data?.detail || 'Failed to fetch catalog data.');
      } else {
        setError('An unexpected error occurred while fetching catalog data.');
      }
    } finally {
      setLoading(false);
    }
  }, []);

  // Load initial catalog data on mount
  useEffect(() => {
    fetchRecords(DEFAULT_FILTER_STATE);
  }, [fetchRecords]);

  const handleFilterChange = (newFilters: FilterState) => {
    setFilters(newFilters);
    fetchRecords(newFilters);
  };

  const handleReset = async () => {
    setFilters(DEFAULT_FILTER_STATE);
    setLoading(true);
    setError(null);
    try {
      const result = await resetFilters();
      setRecords(result.records);
      setTotalCount(result.total_count);
    } catch {
      setError('Failed to reset filters.');
    } finally {
      setLoading(false);
    }
  };

  const handleSort = (key: string, order: SortOrder) => {
    const newFilters: FilterState = { ...filters, sortBy: key, sortOrder: order };
    setFilters(newFilters);
    fetchRecords(newFilters);
  };

  return (
    <div className="page skyla-page catalog-browser-page">
      <h2>Catalog Browser</h2>
      <p>Browse, filter, and search analyzer specifications and analyte data.</p>

      <FilterPanel
        filters={filters}
        onFilterChange={handleFilterChange}
        onReset={handleReset}
      />

      {loading && <LoadingSpinner message="Searching catalog..." />}

      {error && <ErrorMessage message={error} title="Search Error" onRetry={() => fetchRecords(filters)} />}

      {!loading && !error && hasSearched && records.length === 0 && (
        <EmptyStateMessage filters={filters} onReset={handleReset} />
      )}

      {!loading && !error && records.length > 0 && (
        <section aria-label="Catalog search results">
          <p style={{ fontSize: '0.875rem', color: '#6b7280', marginBottom: '0.75rem' }}>
            Showing {records.length} of {totalCount} record{totalCount !== 1 ? 's' : ''}
          </p>
          <SortableTable<FilteredRecord>
            columns={catalogColumns}
            data={records}
            getRowKey={(row) => row.analyte_spec_id}
            onSort={handleSort}
            serverSideSort
            caption="Analyzer catalog records"
          />
        </section>
      )}

      {/* TEa Goals Section */}
      <TeaGoalsSection />
    </div>
  );
}

// =============================================================================
// TEa Goals Lookup Section
// =============================================================================

function TeaGoalsSection() {
  const [teaSpecies, setTeaSpecies] = useState<string>('Dog');
  const [teaResults, setTeaResults] = useState<SpeciesReference[]>([]);
  const [teaLoading, setTeaLoading] = useState(false);
  const [teaError, setTeaError] = useState<string | null>(null);

  const fetchTeaGoals = useCallback(async () => {
    setTeaLoading(true);
    setTeaError(null);
    try {
      const data = await getAnalytesBySpecies(teaSpecies);
      setTeaResults(data);
    } catch {
      setTeaError('Failed to fetch TEa goals. Species may have no data.');
      setTeaResults([]);
    } finally {
      setTeaLoading(false);
    }
  }, [teaSpecies]);

  useEffect(() => {
    fetchTeaGoals();
  }, [fetchTeaGoals]);

  const teaColumns: ColumnDef<SpeciesReference>[] = [
    { key: 'analyte_name', header: 'Analyte', sortable: true, accessor: (r) => r.analyte_name },
    { key: 'species', header: 'Species', sortable: true, accessor: (r) => r.species },
    { key: 'reference_interval', header: 'Ref Interval', sortable: false,
      accessor: (r) => r.reference_interval_low,
      render: (r) => `${r.reference_interval_low.toFixed(2)} – ${r.reference_interval_high.toFixed(2)}` },
    { key: 'cutoff_value', header: 'Cutoff', sortable: true, align: 'right',
      accessor: (r) => r.cutoff_value,
      render: (r) => r.cutoff_value != null ? r.cutoff_value.toFixed(2) : '—' },
    { key: 'clinical_range', header: 'Clinical Range', sortable: false,
      accessor: (r) => r.clinical_range_low,
      render: (r) => `${r.clinical_range_low.toFixed(2)} – ${r.clinical_range_high.toFixed(2)}` },
    { key: 'unit', header: 'Unit', sortable: false, accessor: (r) => r.unit },
    { key: 'clinical_tea_goal', header: 'TEa Goal (%)', sortable: true, align: 'right',
      accessor: (r) => r.clinical_tea_goal,
      render: (r) => r.clinical_tea_goal != null ? `${r.clinical_tea_goal}%` : '—' },
    { key: 'tea_source', header: 'TEa Source', sortable: true, accessor: (r) => r.tea_source ?? '',
      render: (r) => r.tea_source ?? '—' },
    { key: 'optimal_wavelength_nm', header: 'Wavelength (nm)', sortable: true, align: 'right',
      accessor: (r) => r.optimal_wavelength_nm,
      render: (r) => r.optimal_wavelength_nm != null ? `${r.optimal_wavelength_nm}` : 'N/A (ISE)' },
    { key: 'requires_species_specific_cal', header: 'Species-Specific Cal', sortable: true,
      align: 'center', accessor: (r) => r.requires_species_specific_cal ? 1 : 0,
      render: (r) => r.requires_species_specific_cal ? '⚠ Yes' : 'No' },
  ];

  return (
    <section style={{ marginTop: '3rem', borderTop: '1px solid #e5e7eb', paddingTop: '2rem' }}>
      <h3>Species References &amp; Clinical TEa Goals</h3>
      <p style={{ fontSize: '0.8125rem', color: '#6b7280', marginBottom: '1rem' }}>
        Reference intervals, clinical TEa goals, and optimal wavelengths for veterinary analytes.
        Source: ASVCP Guidelines (Harr et al. 2013), biological variation data.
      </p>

      <div style={{ display: 'flex', gap: '1rem', alignItems: 'flex-end', marginBottom: '1rem' }}>
        <div className="form-field">
          <label htmlFor="tea-species-select">Species</label>
          <select
            id="tea-species-select"
            value={teaSpecies}
            onChange={(e) => setTeaSpecies(e.target.value)}
          >
            <option value="Dog">Dog</option>
            <option value="Cat">Cat</option>
            <option value="Horse">Horse</option>
            <option value="Avian">Avian</option>
          </select>
        </div>
      </div>

      {teaLoading && <LoadingSpinner size="small" message="Loading TEa goals..." />}
      {teaError && <ErrorMessage message={teaError} />}

      {!teaLoading && !teaError && teaResults.length > 0 && (
        <SortableTable<SpeciesReference>
          columns={teaColumns}
          data={teaResults}
          getRowKey={(r) => `${r.analyte_name}-${r.species}`}
          caption={`Clinical TEa goals for ${teaSpecies}`}
        />
      )}
    </section>
  );
}

export default CatalogBrowserPage;
