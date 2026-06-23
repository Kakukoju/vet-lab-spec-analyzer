/**
 * Curve Fitting page — fits calibration curve models to concentration-OD data.
 * Covers Requirements R2.1–R2.7.
 */

import { useState, useCallback } from 'react';
import { fitCurves, recommendModel } from '../api/client';
import { LoadingSpinner, ErrorMessage, SortableTable } from '../components/shared';
import type { ColumnDef } from '../components/shared';
import type { CurveFitResult, CurveFitRecommendResponse, CurveFitRequest } from '../types';

// =============================================================================
// Types
// =============================================================================

interface DataPoint {
  id: number;
  concentration: string;
  odValue: string;
}

interface LinearRangeInfo {
  low: number;
  high: number;
}

interface EffectiveSlopeInfo {
  model: string;
  slopeAtMin: number;
  slopeAtMax: number;
  minOD: number;
  maxOD: number;
}

// =============================================================================
// Sub-Components
// =============================================================================

/** DataPointsInput — table for entering concentration-OD pairs (min 4). */
function DataPointsInput({
  dataPoints,
  onAdd,
  onRemove,
  onChange,
}: {
  dataPoints: DataPoint[];
  onAdd: () => void;
  onRemove: (id: number) => void;
  onChange: (id: number, field: 'concentration' | 'odValue', value: string) => void;
}) {
  return (
    <div>
      <h4 className="skyla-section-title">Concentration–OD Data Points</h4>
      <table className="skyla-table">
        <thead>
          <tr>
            <th>#</th>
            <th>Concentration</th>
            <th>OD Value</th>
            <th>Action</th>
          </tr>
        </thead>
        <tbody>
          {dataPoints.map((dp, idx) => (
            <tr key={dp.id}>
              <td>{idx + 1}</td>
              <td>
                <input
                  className="skyla-input"
                  type="number"
                  step="any"
                  value={dp.concentration}
                  onChange={(e) => onChange(dp.id, 'concentration', e.target.value)}
                  aria-label={`Concentration point ${idx + 1}`}
                />
              </td>
              <td>
                <input
                  className="skyla-input"
                  type="number"
                  step="any"
                  value={dp.odValue}
                  onChange={(e) => onChange(dp.id, 'odValue', e.target.value)}
                  aria-label={`OD value point ${idx + 1}`}
                />
              </td>
              <td>
                <button
                  className="skyla-btn skyla-btn-danger"
                  onClick={() => onRemove(dp.id)}
                  disabled={dataPoints.length <= 1}
                  aria-label={`Remove data point ${idx + 1}`}
                >
                  ✕
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <button className="skyla-btn skyla-btn-add" onClick={onAdd} style={{ marginTop: '0.5rem' }}>
        + Add Data Point
      </button>
      {dataPoints.length < 4 && (
        <p style={{ color: '#b91c1c', fontSize: '0.8125rem', marginTop: '0.5rem' }}>
          At least 4 data points are required for curve fitting.
        </p>
      )}
    </div>
  );
}

/** CurveFitResultsTable — displays R², model type, coefficients. */
function CurveFitResultsTable({
  results,
  recommendedModel,
}: {
  results: CurveFitResult[];
  recommendedModel: CurveFitResult | null;
}) {
  const columns: ColumnDef<CurveFitResult>[] = [
    {
      key: 'model',
      header: 'Model Type',
      accessor: (r) => r.model,
      render: (r) => (
        <span style={{ fontWeight: recommendedModel?.model === r.model ? 700 : 400 }}>
          {r.model}
          {recommendedModel?.model === r.model && (
            <span style={{ marginLeft: '0.5rem', color: '#16a34a', fontSize: '0.75rem' }}>
              ★ Recommended
            </span>
          )}
        </span>
      ),
    },
    {
      key: 'r_squared',
      header: 'R²',
      sortable: true,
      align: 'right',
      accessor: (r) => r.r_squared,
      render: (r) => (
        <span style={{ color: r.r_squared >= 0.995 ? '#16a34a' : '#b91c1c' }}>
          {r.r_squared.toFixed(6)}
        </span>
      ),
    },
    {
      key: 'coefficients',
      header: 'Coefficients',
      render: (r) => r.coefficients.map((c) => c.toPrecision(5)).join(', '),
    },
  ];

  return (
    <SortableTable<CurveFitResult>
      columns={columns}
      data={results}
      getRowKey={(r) => r.model}
      caption="Curve Fit Results"
    />
  );
}

/** ModelComparisonChart — simple text/table visualization of fitted curves. */
function ModelComparisonChart({ results }: { results: CurveFitResult[] }) {
  if (results.length === 0) return null;
  const maxBarWidth = 40;

  return (
    <div style={{ marginTop: '1rem' }}>
      <h4 className="skyla-section-title">Model Comparison (R² bar chart)</h4>
      <div style={{ fontFamily: 'monospace', fontSize: '0.8125rem' }}>
        {results.map((r) => {
          const barLen = Math.round(r.r_squared * maxBarWidth);
          const bar = '█'.repeat(barLen) + '░'.repeat(maxBarWidth - barLen);
          return (
            <div key={r.model} style={{ marginBottom: '0.25rem' }}>
              <span style={{ display: 'inline-block', width: '110px' }}>
                {r.model.padEnd(12)}
              </span>
              <span>{bar}</span>
              <span style={{ marginLeft: '0.5rem' }}>{r.r_squared.toFixed(6)}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

/** PiecewiseModelSuggestion — shown when no model achieves R² >= 0.995. */
function PiecewiseModelSuggestion({ message }: { message: string }) {
  return (
    <div className="skyla-alert-warning" style={{ marginTop: '1rem' }}>
      <h4 style={{ margin: '0 0 0.5rem 0' }}>Piecewise Model Suggestion</h4>
      <p style={{ margin: 0, fontSize: '0.875rem' }}>{message}</p>
      <p style={{ margin: '0.5rem 0 0 0', fontSize: '0.8125rem' }}>
        No single model achieved R² ≥ 0.995. Consider using a multi-segment
        piecewise model (max 4 segments) for better fit across the entire
        concentration range.
      </p>
    </div>
  );
}

/** EffectiveSlopeDisplay — effective slope at min/max for non-linear models. */
function EffectiveSlopeDisplay({ slopes }: { slopes: EffectiveSlopeInfo[] }) {
  if (slopes.length === 0) return null;

  return (
    <div style={{ marginTop: '1rem' }}>
      <h4 className="skyla-section-title">Effective Slope (dConc/dOD) at OD Endpoints</h4>
      <table className="skyla-table">
        <thead>
          <tr>
            <th>Model</th>
              <th>Min OD</th>
              <th>Slope @ Min</th>
              <th>Max OD</th>
              <th>Slope @ Max</th>
          </tr>
        </thead>
        <tbody>
          {slopes.map((s) => (
            <tr key={s.model}>
              <td>{s.model}</td>
              <td style={{ textAlign: 'right' }}>{s.minOD.toPrecision(4)}</td>
              <td style={{ textAlign: 'right' }}>{s.slopeAtMin.toPrecision(5)}</td>
              <td style={{ textAlign: 'right' }}>{s.maxOD.toPrecision(4)}</td>
              <td style={{ textAlign: 'right' }}>{s.slopeAtMax.toPrecision(5)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** LinearRangeDisplay — concentration range where linearity holds. */
function LinearRangeDisplay({ range }: { range: LinearRangeInfo | null }) {
  if (!range) return null;

  return (
    <div style={{ marginTop: '1rem' }}>
      <h4 className="skyla-section-title">Linear Range Identification</h4>
      <div className="skyla-alert-success">
        <p style={{ margin: 0 }}>
          <strong>Linear concentration range:</strong>{' '}
          {range.low.toPrecision(4)} – {range.high.toPrecision(4)}
        </p>
        <p style={{ margin: '0.25rem 0 0 0', fontSize: '0.8125rem' }}>
          Within this range, deviation from linear fit is within optical
          resolution. Non-linear correction is required outside this range.
        </p>
      </div>
    </div>
  );
}

// =============================================================================
// Helpers
// =============================================================================

function computeEffectiveSlopes(
  results: CurveFitResult[],
  odValues: number[],
): EffectiveSlopeInfo[] {
  const minOD = Math.min(...odValues);
  const maxOD = Math.max(...odValues);
  const slopes: EffectiveSlopeInfo[] = [];

  for (const r of results) {
    if (r.model === 'linear') continue;

    let slopeAtMin = 0;
    let slopeAtMax = 0;

    if (r.model === 'quadratic' && r.coefficients.length >= 2) {
      // OD = a*C² + b*C + c → dOD/dC = 2a*C + b
      const [a, b] = r.coefficients;
      slopeAtMin = 2 * a * minOD + b;
      slopeAtMax = 2 * a * maxOD + b;
    } else if (r.model === 'logarithmic' && r.coefficients.length >= 1) {
      // OD = a*ln(C) + b → dOD/dC = a/C
      const [a] = r.coefficients;
      slopeAtMin = minOD > 0 ? a / minOD : 0;
      slopeAtMax = maxOD > 0 ? a / maxOD : 0;
    }

    slopes.push({
      model: r.model,
      slopeAtMin,
      slopeAtMax,
      minOD,
      maxOD,
    });
  }

  return slopes;
}

function estimateLinearRange(
  results: CurveFitResult[],
  concentrations: number[],
  odValues: number[],
  opticalResolution: number = 0.01,
): LinearRangeInfo | null {
  const linearResult = results.find((r) => r.model === 'linear');
  if (!linearResult || concentrations.length < 4) return null;

  const [a, b] = linearResult.coefficients;
  const sorted = concentrations
    .map((c, i) => ({ c, od: odValues[i] }))
    .sort((x, y) => x.c - y.c);

  let low = sorted[0].c;
  let high = sorted[sorted.length - 1].c;

  // Walk from low end: find first point within linear tolerance
  for (const { c, od } of sorted) {
    const linearConcentration = a * od + b;
    if (Math.abs(c - linearConcentration) <= Math.abs(a) * opticalResolution) {
      low = c;
      break;
    }
  }

  // Walk from high end: find last point within linear tolerance
  for (let i = sorted.length - 1; i >= 0; i--) {
    const { c, od } = sorted[i];
    const linearConcentration = a * od + b;
    if (Math.abs(c - linearConcentration) <= Math.abs(a) * opticalResolution) {
      high = c;
      break;
    }
  }

  // Fallback: if everything is linear, use full range
  if (low >= high) {
    low = sorted[0].c;
    high = sorted[sorted.length - 1].c;
  }

  return { low, high };
}

// =============================================================================
// Main Page Component
// =============================================================================

export function CurveFittingPage() {
  const [analyteName, setAnalyteName] = useState('');
  const [species, setSpecies] = useState('');
  const [dataPoints, setDataPoints] = useState<DataPoint[]>([
    { id: 1, concentration: '', odValue: '' },
    { id: 2, concentration: '', odValue: '' },
    { id: 3, concentration: '', odValue: '' },
    { id: 4, concentration: '', odValue: '' },
  ]);
  const [nextId, setNextId] = useState(5);

  const [fitResults, setFitResults] = useState<CurveFitResult[] | null>(null);
  const [recommendation, setRecommendation] = useState<CurveFitRecommendResponse | null>(null);
  const [effectiveSlopes, setEffectiveSlopes] = useState<EffectiveSlopeInfo[]>([]);
  const [linearRange, setLinearRange] = useState<LinearRangeInfo | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleAddPoint = useCallback(() => {
    setDataPoints((prev) => [...prev, { id: nextId, concentration: '', odValue: '' }]);
    setNextId((n) => n + 1);
  }, [nextId]);

  const handleRemovePoint = useCallback((id: number) => {
    setDataPoints((prev) => prev.filter((dp) => dp.id !== id));
  }, []);

  const handleChangePoint = useCallback(
    (id: number, field: 'concentration' | 'odValue', value: string) => {
      setDataPoints((prev) =>
        prev.map((dp) => (dp.id === id ? { ...dp, [field]: value } : dp)),
      );
    },
    [],
  );

  const buildRequest = useCallback((): CurveFitRequest | null => {
    const concentrations: number[] = [];
    const od_values: number[] = [];

    for (const dp of dataPoints) {
      const c = parseFloat(dp.concentration);
      const od = parseFloat(dp.odValue);
      if (isNaN(c) || isNaN(od)) return null;
      concentrations.push(c);
      od_values.push(od);
    }

    if (concentrations.length < 4) return null;

    return {
      analyte: analyteName.trim() || 'Unknown',
      species: species.trim() || 'Unknown',
      concentrations,
      od_values,
    };
  }, [dataPoints, analyteName, species]);

  const handleFitAll = useCallback(async () => {
    const request = buildRequest();
    if (!request) {
      setError('Please enter at least 4 valid data points with numeric values.');
      return;
    }
    setLoading(true);
    setError(null);
    setFitResults(null);
    setRecommendation(null);
    setEffectiveSlopes([]);
    setLinearRange(null);

    try {
      const results = await fitCurves(request);
      setFitResults(results);
      setEffectiveSlopes(computeEffectiveSlopes(results, request.od_values));
      setLinearRange(estimateLinearRange(results, request.concentrations, request.od_values));
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Failed to fit curves.';
      setError(msg);
    } finally {
      setLoading(false);
    }
  }, [buildRequest]);

  const handleRecommend = useCallback(async () => {
    const request = buildRequest();
    if (!request) {
      setError('Please enter at least 4 valid data points with numeric values.');
      return;
    }
    setLoading(true);
    setError(null);

    try {
      const result = await recommendModel(request);
      setRecommendation(result);
      if (!fitResults) {
        setFitResults(result.all_results);
        setEffectiveSlopes(computeEffectiveSlopes(result.all_results, request.od_values));
        setLinearRange(estimateLinearRange(result.all_results, request.concentrations, request.od_values));
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Failed to get recommendation.';
      setError(msg);
    } finally {
      setLoading(false);
    }
  }, [buildRequest, fitResults]);

  const showPiecewise = fitResults !== null && fitResults.every((r) => r.r_squared < 0.995);
  const validPointCount = dataPoints.filter(
    (dp) => dp.concentration !== '' && dp.odValue !== '',
  ).length;

  return (
    <div className="skyla-page">
      <h2>Curve Fitting</h2>
      <p>
        Fit calibration curve models (Linear, Quadratic, Logarithmic) to
        concentration–OD data and identify the optimal model.
      </p>

      {/* Input Section */}
      <div className="skyla-card">
        <div className="skyla-form-grid" style={{ marginBottom: '1rem' }}>
          <div className="skyla-form-field">
            <label htmlFor="analyte-name">Analyte Name</label>
            <input
              id="analyte-name"
              className="skyla-input"
              type="text"
              value={analyteName}
              onChange={(e) => setAnalyteName(e.target.value)}
              placeholder="e.g., ALB, BUN, GLU"
            />
          </div>
          <div className="skyla-form-field">
            <label htmlFor="species-input">Species</label>
            <input
              id="species-input"
              className="skyla-input"
              type="text"
              value={species}
              onChange={(e) => setSpecies(e.target.value)}
              placeholder="e.g., Dog, Cat, Horse, Avian"
            />
          </div>
        </div>

        <DataPointsInput
          dataPoints={dataPoints}
          onAdd={handleAddPoint}
          onRemove={handleRemovePoint}
          onChange={handleChangePoint}
        />

        <div style={{ display: 'flex', gap: '0.75rem', marginTop: '1rem' }}>
          <button
            className="skyla-btn skyla-btn-primary"
            onClick={handleFitAll}
            disabled={loading || validPointCount < 4}
          >
            Fit All Models
          </button>
          <button
            className="skyla-btn skyla-btn-secondary"
            onClick={handleRecommend}
            disabled={loading || validPointCount < 4}
          >
            Get Recommendation
          </button>
        </div>
      </div>

      {loading && <LoadingSpinner message="Fitting curves..." />}
      {error && <ErrorMessage message={error} onRetry={() => setError(null)} />}

      {/* Results Section */}
      {fitResults && !loading && (
        <div className="skyla-card">
          <h3 className="skyla-section-title">Fit Results</h3>

          <CurveFitResultsTable
            results={fitResults}
            recommendedModel={recommendation?.recommended ?? null}
          />

          <ModelComparisonChart results={fitResults} />

          {recommendation && (
            <div className={recommendation.recommended ? 'skyla-alert-success' : 'skyla-alert-warning'} style={{ marginTop: '1rem' }}>
              <strong>Recommendation:</strong> {recommendation.message}
            </div>
          )}

          {showPiecewise && (
            <PiecewiseModelSuggestion
              message={
                recommendation?.message ||
                'None of the supported models (Linear, Quadratic, Logarithmic) achieved R² ≥ 0.995 for this dataset.'
              }
            />
          )}

          {/* Model Details Section */}
          <div style={{ marginTop: '1.5rem' }}>
            <h3 className="skyla-section-title">Model Details</h3>
            <EffectiveSlopeDisplay slopes={effectiveSlopes} />
            <LinearRangeDisplay range={linearRange} />
          </div>
        </div>
      )}
    </div>
  );
}

export default CurveFittingPage;
