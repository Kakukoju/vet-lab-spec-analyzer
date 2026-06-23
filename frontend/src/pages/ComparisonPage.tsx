/**
 * Comparison page — side-by-side analyzer specification comparison.
 * Covers Requirements: R5.5, R5.6, R5.7, R5.8, R7.1, R7.2, R7.3, R7.4, R7.5, R7.6
 */
import { useState, useEffect, useCallback } from 'react';
import { getAnalyzers, compareAnalyzers, exportComparison } from '../api/client';
import { LoadingSpinner, ErrorMessage, EmptyState, SortableTable } from '../components/shared';
import type { ColumnDef } from '../components/shared';
import type {
  AnalyzerSpec,
  ComparisonRequest,
  ComparisonTable,
  ComparisonRow,
  TaeWarning,
  ExportFormat,
  Species,
} from '../types';

// =============================================================================
// Sub-components
// =============================================================================

interface AnalyzerSelectorProps {
  analyzers: AnalyzerSpec[];
  selected: number[];
  onChange: (ids: number[]) => void;
  maxSelection: number;
}

/** Multi-select checklist for choosing analyzers to compare (max 10). */
function AnalyzerSelector({ analyzers, selected, onChange, maxSelection }: AnalyzerSelectorProps) {
  const handleToggle = (id: number) => {
    if (selected.includes(id)) {
      onChange(selected.filter((s) => s !== id));
    } else if (selected.length < maxSelection) {
      onChange([...selected, id]);
    }
  };

  return (
    <fieldset className="analyzer-selector">
      <legend>Select Analyzers to Compare (2–{maxSelection})</legend>
      <p style={{ fontSize: '0.8125rem', color: '#6b7280', margin: '0 0 0.75rem' }}>
        {selected.length} of {maxSelection} selected
      </p>
      <div
        style={{
          maxHeight: '240px',
          overflowY: 'auto',
          border: '1px solid #e5e7eb',
          borderRadius: '6px',
          padding: '0.5rem',
        }}
        role="group"
        aria-label="Analyzer selection list"
      >
        {analyzers.map((analyzer) => {
          const isSelected = selected.includes(analyzer.id);
          const isDisabled = !isSelected && selected.length >= maxSelection;

          return (
            <label
              key={analyzer.id}
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: '0.5rem',
                padding: '0.375rem 0.5rem',
                borderRadius: '4px',
                cursor: isDisabled ? 'not-allowed' : 'pointer',
                opacity: isDisabled ? 0.5 : 1,
                backgroundColor: isSelected ? '#eff6ff' : 'transparent',
              }}
            >
              <input
                type="checkbox"
                checked={isSelected}
                disabled={isDisabled}
                onChange={() => handleToggle(analyzer.id)}
                aria-label={`${analyzer.manufacturer} ${analyzer.model_name}`}
              />
              <span style={{ fontSize: '0.875rem' }}>
                <strong>{analyzer.manufacturer}</strong> — {analyzer.model_name}
                <span style={{ color: '#6b7280', marginLeft: '0.5rem' }}>
                  ({analyzer.category})
                </span>
              </span>
            </label>
          );
        })}
      </div>
    </fieldset>
  );
}

interface SpeciesFilterProps {
  value: string | null;
  onChange: (value: string | null) => void;
}

/** Optional species filter dropdown for narrowing comparison. */
function SpeciesFilter({ value, onChange }: SpeciesFilterProps) {
  const speciesOptions: Species[] = ['Dog', 'Cat', 'Horse', 'Avian'];

  return (
    <div className="form-field">
      <label htmlFor="comparison-species-filter">Species Filter (optional)</label>
      <select
        id="comparison-species-filter"
        value={value || ''}
        onChange={(e) => onChange(e.target.value || null)}
      >
        <option value="">All Species</option>
        {speciesOptions.map((sp) => (
          <option key={sp} value={sp}>
            {sp}
          </option>
        ))}
      </select>
    </div>
  );
}


interface TaeWarningIndicatorsProps {
  warnings: TaeWarning[];
}

/** Displays visual TAE exceedance warnings with numeric difference and top factors. */
function TaeWarningIndicators({ warnings }: TaeWarningIndicatorsProps) {
  if (warnings.length === 0) return null;

  return (
    <section className="tae-warnings" aria-label="TAE warning indicators">
      <h3 style={{ fontSize: '1rem', marginBottom: '0.75rem' }}>
        ⚠ TAE Exceedance Warnings
      </h3>
      <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
        {warnings.map((warning, idx) => (
          <div
            key={`${warning.analyte}-${idx}`}
            role="alert"
            style={{
              padding: '0.75rem 1rem',
              borderRadius: '6px',
              backgroundColor: '#fffbeb',
              border: '1px solid #fde68a',
              color: '#92400e',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <span aria-hidden="true" style={{ fontSize: '1.25rem' }}>⚠</span>
              <strong>{warning.analyte}</strong>
              <span style={{ fontSize: '0.8125rem' }}>
                — Baseline TAE ({warning.baseline_tae.toFixed(2)}%) exceeds reference (
                {warning.reference_tae.toFixed(2)}%)
              </span>
            </div>
            <div style={{ marginTop: '0.375rem', fontSize: '0.8125rem', paddingLeft: '2rem' }}>
              <span style={{ fontWeight: 600 }}>
                Difference: +{warning.difference.toFixed(2)}%
              </span>
              {warning.top_influencing_factors.length > 0 && (
                <span style={{ marginLeft: '1rem', color: '#78350f' }}>
                  Top factors: {warning.top_influencing_factors.join(', ')}
                </span>
              )}
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}

interface FootnoteSectionProps {
  footnotes: string[];
  uncertaintyNotes: Map<number, string>;
}

/** Displays numbered footnotes for data source citations and uncertainty notes. */
function FootnoteSection({ footnotes, uncertaintyNotes }: FootnoteSectionProps) {
  if (footnotes.length === 0 && uncertaintyNotes.size === 0) return null;

  return (
    <section className="footnote-section" aria-label="Footnotes and citations">
      <h3 style={{ fontSize: '1rem', marginBottom: '0.5rem' }}>Footnotes</h3>
      <ol style={{ margin: 0, paddingLeft: '1.25rem', fontSize: '0.8125rem', color: '#4b5563' }}>
        {footnotes.map((note, idx) => (
          <li key={`fn-${idx}`} id={`footnote-${idx + 1}`} style={{ marginBottom: '0.25rem' }}>
            {note}
          </li>
        ))}
      </ol>
      {uncertaintyNotes.size > 0 && (
        <div style={{ marginTop: '0.75rem' }}>
          <h4 style={{ fontSize: '0.875rem', marginBottom: '0.375rem' }}>Uncertainty Notes</h4>
          <ul
            style={{
              margin: 0,
              paddingLeft: '1.25rem',
              fontSize: '0.8125rem',
              color: '#4b5563',
              listStyle: 'none',
            }}
          >
            {Array.from(uncertaintyNotes.entries()).map(([idx, note]) => (
              <li key={`un-${idx}`} style={{ marginBottom: '0.25rem' }}>
                <sup style={{ color: '#3b82f6', fontWeight: 600 }}>{idx}</sup> {note}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

interface ExportControlsProps {
  onExport: (format: ExportFormat) => void;
  disabled: boolean;
  exporting: boolean;
}

/** CSV and PDF export buttons. */
function ExportControls({ onExport, disabled, exporting }: ExportControlsProps) {
  return (
    <div
      className="export-controls"
      style={{ display: 'flex', gap: '0.75rem', alignItems: 'center' }}
    >
      <button
        onClick={() => onExport('csv')}
        disabled={disabled || exporting}
        style={{
          padding: '0.5rem 1rem',
          fontSize: '0.875rem',
          backgroundColor: '#10b981',
          border: 'none',
          borderRadius: '4px',
          color: '#fff',
          cursor: disabled || exporting ? 'not-allowed' : 'pointer',
          opacity: disabled || exporting ? 0.6 : 1,
        }}
      >
        {exporting ? 'Exporting...' : 'Export CSV'}
      </button>
      <button
        onClick={() => onExport('pdf')}
        disabled={disabled || exporting}
        style={{
          padding: '0.5rem 1rem',
          fontSize: '0.875rem',
          backgroundColor: '#6366f1',
          border: 'none',
          borderRadius: '4px',
          color: '#fff',
          cursor: disabled || exporting ? 'not-allowed' : 'pointer',
          opacity: disabled || exporting ? 0.6 : 1,
        }}
      >
        {exporting ? 'Exporting...' : 'Export PDF'}
      </button>
    </div>
  );
}


// =============================================================================
// Flat row type for SortableTable display
// =============================================================================

interface FlatComparisonRow {
  key: string;
  analyte: string;
  species: string;
  model_name: string;
  curve_model: string;
  minimum_slope: number | null;
  lod: number | null;
  loq: number | null;
  range_low: number | null;
  range_high: number | null;
  tae_percent: number | null;
  cv_percent: number | null;
  data_source: string;
  uncertainty_notes: string[];
}

/** Flatten the nested ComparisonTable rows into a flat array for SortableTable. */
function flattenComparisonRows(
  table: ComparisonTable,
  _columns: string[],
): FlatComparisonRow[] {
  const flat: FlatComparisonRow[] = [];

  for (const [analyte, modelMap] of Object.entries(table.rows)) {
    for (const [modelName, row] of Object.entries(modelMap as Record<string, ComparisonRow>)) {
      flat.push({
        key: `${analyte}-${modelName}`,
        analyte,
        species: row.species,
        model_name: modelName,
        curve_model: row.curve_model,
        minimum_slope: row.minimum_slope,
        lod: row.lod,
        loq: row.loq,
        range_low: row.reportable_range ? row.reportable_range[0] : null,
        range_high: row.reportable_range ? row.reportable_range[1] : null,
        tae_percent: row.tae_percent,
        cv_percent: row.cv_percent,
        data_source: row.data_source,
        uncertainty_notes: row.uncertainty_notes,
      });
    }
  }

  return flat;
}

// =============================================================================
// Main Page Component
// =============================================================================

export function ComparisonPage() {
  // Analyzer list state
  const [analyzers, setAnalyzers] = useState<AnalyzerSpec[]>([]);
  const [analyzersLoading, setAnalyzersLoading] = useState<boolean>(true);
  const [analyzersError, setAnalyzersError] = useState<string | null>(null);

  // Selection state
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [speciesFilter, setSpeciesFilter] = useState<string | null>(null);

  // Comparison result state
  const [comparisonResult, setComparisonResult] = useState<ComparisonTable | null>(null);
  const [compareLoading, setCompareLoading] = useState<boolean>(false);
  const [compareError, setCompareError] = useState<string | null>(null);

  // Export state
  const [exporting, setExporting] = useState<boolean>(false);
  const [exportError, setExportError] = useState<string | null>(null);

  // Fetch available analyzers on mount
  useEffect(() => {
    let cancelled = false;

    async function fetchAnalyzers() {
      try {
        const data = await getAnalyzers();
        if (!cancelled) {
          setAnalyzers(data);
          setAnalyzersError(null);
        }
      } catch {
        if (!cancelled) {
          setAnalyzersError('Failed to load analyzer list. Please try again.');
        }
      } finally {
        if (!cancelled) {
          setAnalyzersLoading(false);
        }
      }
    }

    fetchAnalyzers();
    return () => { cancelled = true; };
  }, []);

  // Handle comparison request
  const handleCompare = useCallback(async () => {
    if (selectedIds.length < 2) return;

    setCompareLoading(true);
    setCompareError(null);
    setComparisonResult(null);
    setExportError(null);

    const request: ComparisonRequest = {
      model_ids: selectedIds,
      species: speciesFilter,
      analytes: null,
      include_baseline: false,
      baseline_spec: null,
    };

    try {
      const data = await compareAnalyzers(request);
      setComparisonResult(data);
    } catch (err: unknown) {
      if (err && typeof err === 'object' && 'response' in err) {
        const axiosErr = err as { response?: { data?: { detail?: string | { msg: string }[] } } };
        const detail = axiosErr.response?.data?.detail;
        if (typeof detail === 'string') {
          setCompareError(detail);
        } else if (Array.isArray(detail)) {
          setCompareError(detail.map((d) => d.msg).join('; '));
        } else {
          setCompareError('Comparison failed. Please check your selections.');
        }
      } else {
        setCompareError('An unexpected error occurred during comparison.');
      }
    } finally {
      setCompareLoading(false);
    }
  }, [selectedIds, speciesFilter]);

  // Handle export
  const handleExport = useCallback(async (format: ExportFormat) => {
    if (!comparisonResult) return;

    setExporting(true);
    setExportError(null);

    try {
      const blob = await exportComparison(format, {
        model_ids: selectedIds,
        format,
        include_citations: true,
        include_uncertainty_notes: true,
        include_computation_params: true,
        species: speciesFilter,
        analytes: null,
        include_baseline: false,
        baseline_spec: null,
        computation_params: null,
      });

      // Trigger download
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `comparison_export.${format}`;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      URL.revokeObjectURL(url);
    } catch {
      setExportError(`Export failed for ${format.toUpperCase()} format. Please try again.`);
    } finally {
      setExporting(false);
    }
  }, [comparisonResult, selectedIds, speciesFilter]);

  // Build table columns for SortableTable
  const tableColumns: ColumnDef<FlatComparisonRow>[] = [
    {
      key: 'analyte',
      header: 'Analyte',
      sortable: true,
      accessor: (row) => row.analyte,
    },
    {
      key: 'species',
      header: 'Species',
      sortable: true,
      accessor: (row) => row.species,
    },
    {
      key: 'model_name',
      header: 'Model Name',
      sortable: true,
      accessor: (row) => row.model_name,
    },
    {
      key: 'minimum_slope',
      header: 'Min Slope',
      sortable: true,
      align: 'right',
      accessor: (row) => row.minimum_slope,
      render: (row) => (row.minimum_slope != null ? row.minimum_slope.toFixed(4) : '—'),
    },
    {
      key: 'lod',
      header: 'LoD',
      sortable: true,
      align: 'right',
      accessor: (row) => row.lod,
      render: (row) => (row.lod != null ? row.lod.toFixed(4) : '—'),
    },
    {
      key: 'loq',
      header: 'LoQ',
      sortable: true,
      align: 'right',
      accessor: (row) => row.loq,
      render: (row) => (row.loq != null ? row.loq.toFixed(4) : '—'),
    },
    {
      key: 'range_low',
      header: 'Range Low',
      sortable: true,
      align: 'right',
      accessor: (row) => row.range_low,
      render: (row) => (row.range_low != null ? row.range_low.toFixed(2) : '—'),
    },
    {
      key: 'range_high',
      header: 'Range High',
      sortable: true,
      align: 'right',
      accessor: (row) => row.range_high,
      render: (row) => (row.range_high != null ? row.range_high.toFixed(2) : '—'),
    },
    {
      key: 'tae_percent',
      header: 'TAE%',
      sortable: true,
      align: 'right',
      accessor: (row) => row.tae_percent,
      render: (row) => {
        if (row.tae_percent == null) return '—';
        // Check if this row has TAE warnings
        const hasWarning = comparisonResult?.warnings.some(
          (w) => w.analyte === row.analyte,
        );
        return (
          <span style={{ color: hasWarning ? '#dc2626' : undefined, fontWeight: hasWarning ? 600 : undefined }}>
            {row.tae_percent.toFixed(2)}%
            {hasWarning && <span aria-label="TAE exceeds reference"> ⚠</span>}
          </span>
        );
      },
    },
    {
      key: 'cv_percent',
      header: 'CV%',
      sortable: true,
      align: 'right',
      accessor: (row) => row.cv_percent,
      render: (row) => (row.cv_percent != null ? `${row.cv_percent.toFixed(2)}%` : '—'),
    },
    {
      key: 'data_source',
      header: 'Data Source',
      sortable: true,
      accessor: (row) => row.data_source,
      render: (row) => {
        const footnoteIdx = comparisonResult?.footnotes.indexOf(row.data_source);
        const superscript = footnoteIdx != null && footnoteIdx >= 0 ? footnoteIdx + 1 : null;
        return (
          <span>
            {row.data_source}
            {superscript && (
              <sup style={{ color: '#3b82f6', fontWeight: 600, marginLeft: '2px' }}>
                [{superscript}]
              </sup>
            )}
            {row.uncertainty_notes.length > 0 && (
              <sup style={{ color: '#f59e0b', fontWeight: 600, marginLeft: '2px' }}>
                *
              </sup>
            )}
          </span>
        );
      },
    },
  ];

  // Collect uncertainty notes across all rows for FootnoteSection
  const uncertaintyNotesMap = new Map<number, string>();
  if (comparisonResult) {
    let noteIdx = comparisonResult.footnotes.length + 1;
    for (const modelMap of Object.values(comparisonResult.rows)) {
      for (const row of Object.values(modelMap as Record<string, ComparisonRow>)) {
        for (const note of row.uncertainty_notes) {
          if (!Array.from(uncertaintyNotesMap.values()).includes(note)) {
            uncertaintyNotesMap.set(noteIdx, note);
            noteIdx++;
          }
        }
      }
    }
  }

  // Determine if table has no shared analytes (empty rows)
  const hasNoSharedAnalytes =
    comparisonResult != null && Object.keys(comparisonResult.rows).length === 0;

  const flatRows = comparisonResult ? flattenComparisonRows(comparisonResult, comparisonResult.columns) : [];

  // ===========================================================================
  // Render
  // ===========================================================================

  return (
    <div className="page comparison-page">
      <h2>Analyzer Comparison</h2>
      <p>Compare specifications across multiple analyzer models (select 2–10).</p>

      {/* Analyzer loading / error */}
      {analyzersLoading && <LoadingSpinner message="Loading available analyzers..." />}
      {analyzersError && (
        <ErrorMessage
          message={analyzersError}
          title="Load Error"
          onRetry={() => window.location.reload()}
        />
      )}

      {/* Selection section */}
      {!analyzersLoading && !analyzersError && (
        <section className="selection-section" style={{ marginBottom: '1.5rem' }}>
          <AnalyzerSelector
            analyzers={analyzers}
            selected={selectedIds}
            onChange={setSelectedIds}
            maxSelection={10}
          />

          <div style={{ display: 'flex', gap: '1rem', alignItems: 'flex-end', marginTop: '1rem' }}>
            <SpeciesFilter value={speciesFilter} onChange={setSpeciesFilter} />

            <button
              onClick={handleCompare}
              disabled={selectedIds.length < 2 || compareLoading}
              style={{
                padding: '0.5rem 1.5rem',
                fontSize: '0.875rem',
                backgroundColor: '#3b82f6',
                border: 'none',
                borderRadius: '4px',
                color: '#fff',
                cursor: selectedIds.length < 2 || compareLoading ? 'not-allowed' : 'pointer',
                opacity: selectedIds.length < 2 || compareLoading ? 0.6 : 1,
                height: 'fit-content',
              }}
            >
              {compareLoading ? 'Comparing...' : 'Compare'}
            </button>
          </div>

          {selectedIds.length > 0 && selectedIds.length < 2 && (
            <p style={{ fontSize: '0.8125rem', color: '#dc2626', marginTop: '0.5rem' }}>
              Please select at least 2 analyzers to compare.
            </p>
          )}
        </section>
      )}

      {/* Loading / errors for comparison */}
      {compareLoading && <LoadingSpinner message="Generating comparison table..." />}
      {compareError && (
        <ErrorMessage message={compareError} title="Comparison Error" onRetry={handleCompare} />
      )}

      {/* No shared analytes case */}
      {hasNoSharedAnalytes && (
        <EmptyState
          message="No shared analytes found"
          description="The selected analyzer models do not share any common analytes. Try selecting models with overlapping analyte coverage."
        />
      )}

      {/* Comparison results */}
      {comparisonResult && !hasNoSharedAnalytes && flatRows.length > 0 && (
        <section className="results-section" aria-label="Comparison results">
          {/* Export controls at top of results */}
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem' }}>
            <h3 style={{ margin: 0, fontSize: '1rem' }}>Comparison Results</h3>
            <ExportControls
              onExport={handleExport}
              disabled={!comparisonResult}
              exporting={exporting}
            />
          </div>

          {exportError && (
            <ErrorMessage message={exportError} title="Export Error" />
          )}

          {/* TAE warnings */}
          <TaeWarningIndicators warnings={comparisonResult.warnings} />

          {/* Comparison result table */}
          <div style={{ marginTop: '1rem' }}>
            <SortableTable<FlatComparisonRow>
              columns={tableColumns}
              data={flatRows}
              getRowKey={(row) => row.key}
              caption="Side-by-side analyzer specification comparison"
            />
          </div>

          {/* Footnotes */}
          <div style={{ marginTop: '1.5rem' }}>
            <FootnoteSection
              footnotes={comparisonResult.footnotes}
              uncertaintyNotes={uncertaintyNotesMap}
            />
          </div>
        </section>
      )}
    </div>
  );
}

export default ComparisonPage;
