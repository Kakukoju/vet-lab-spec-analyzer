/**
 * Uncertainty Analysis page — evaluates influencing factors and uncertainty budgets.
 * Covers Requirements R3.1–R3.7.
 */
import { useState, useCallback } from 'react';
import { computeUncertainty } from '../api/client';
import { LoadingSpinner, ErrorMessage, SortableTable } from '../components/shared';
import type { ColumnDef } from '../components/shared';
import type {
  CurveModel,
  Species,
  InfluencingFactorType,
  FactorInput,
  UncertaintyBudget,
  FactorContribution,
  UncertaintyRequest,
} from '../types';

// =============================================================================
// Constants
// =============================================================================

const SPECIES_OPTIONS: Species[] = ['Dog', 'Cat', 'Horse', 'Avian'];
const CURVE_MODELS: CurveModel[] = ['linear', 'quadratic', 'logarithmic'];

const FACTOR_LABELS: Record<InfluencingFactorType, string> = {
  wavelength_selection: 'Wavelength Selection',
  optical_path_length: 'Optical Path Length',
  temperature_variation: 'Temperature Variation',
  reagent_stability: 'Reagent Stability',
  matrix_effects: 'Matrix Effects',
};

// =============================================================================
// Sub-component: FactorInputsForm
// =============================================================================

interface FactorFormState {
  wavelength_offset: string;
  wavelength_sensitivity: string;
  path_length_mm: string;
  extinction_coefficient: string;
  concentration: string;
  path_length_tolerance: string;
  temp_range_min: string;
  temp_range_max: string;
  temperature_coefficient: string;
  stability_period_days: string;
  drift_rate_per_day: string;
  bias_percentage: string;
}

const INITIAL_FACTOR_STATE: FactorFormState = {
  wavelength_offset: '',
  wavelength_sensitivity: '',
  path_length_mm: '5.5',
  extinction_coefficient: '',
  concentration: '',
  path_length_tolerance: '0.05',
  temp_range_min: '',
  temp_range_max: '',
  temperature_coefficient: '',
  stability_period_days: '',
  drift_rate_per_day: '',
  bias_percentage: '',
};

interface FactorInputsFormProps {
  state: FactorFormState;
  onChange: (state: FactorFormState) => void;
}

function FactorInputsForm({ state, onChange }: FactorInputsFormProps) {
  const update = (field: keyof FactorFormState, value: string) => {
    onChange({ ...state, [field]: value });
  };

  return (
    <section aria-labelledby="factor-inputs-heading">
      <h3 id="factor-inputs-heading" className="skyla-section-title">
        Factor Inputs
      </h3>

      {/* Wavelength Selection */}
      <div className="skyla-card">
        <h4 className="skyla-section-title">Wavelength Selection</h4>
        <p style={{ margin: '0 0 0.75rem 0', fontSize: '0.75rem', color: '#6b7280', lineHeight: '1.5' }}>
          每個 analyte 有最佳吸收波長（如 ALB@BCG 常用 630nm）。實際光源與最佳波長的偏差會導致靈敏度下降，產生量測不確定性。
        </p>
        <div className="skyla-form-grid">
          <div className="skyla-form-field">
            <label>Wavelength Offset (nm)</label>
            <input
              className="skyla-input"
              type="number"
              step="any"
              value={state.wavelength_offset}
              onChange={(e) => update('wavelength_offset', e.target.value)}
              placeholder="e.g. 2"
              aria-label="Wavelength offset in nanometers"
            />
            <small>實際使用波長與 analyte 最佳吸收峰的偏差量（nm）。例如最佳 630nm 但光源為 632nm → 偏移 2nm。</small>
          </div>
          <div className="skyla-form-field">
            <label>Sensitivity per nm (optional)</label>
            <input
              className="skyla-input"
              type="number"
              step="any"
              value={state.wavelength_sensitivity}
              onChange={(e) => update('wavelength_sensitivity', e.target.value)}
              placeholder="e.g. 1.0"
              aria-label="Sensitivity per nanometer"
            />
            <small>每偏移 1nm 造成的不確定性百分比（%/nm）。典型值 0.5–2%/nm，預設 1.0%/nm。窄吸收峰的 analyte 此值較高。</small>
          </div>
        </div>
      </div>

      {/* Optical Path Length */}
      <div className="skyla-card">
        <h4 className="skyla-section-title">Optical Path Length</h4>
        <p style={{ margin: '0 0 0.75rem 0', fontSize: '0.75rem', color: '#6b7280', lineHeight: '1.5' }}>
          根據 Beer-Lambert 定律（A = ε × l × C），光徑長度直接影響吸光度。光徑製造公差會造成 OD 系統偏差，等比例影響所有濃度的量測結果。
        </p>
        <div className="skyla-form-grid">
          <div className="skyla-form-field">
            <label>Path Length (mm)</label>
            <input
              className="skyla-input"
              type="number"
              step="any"
              value={state.path_length_mm}
              onChange={(e) => update('path_length_mm', e.target.value)}
              placeholder="e.g. 10"
              aria-label="Path length in millimeters"
            />
            <small>光束通過比色杯/反應槽的距離。常見值：5mm（微量）、8–10mm（標準）。</small>
          </div>
          <div className="skyla-form-field">
            <label>Extinction Coefficient (ε)</label>
            <input
              className="skyla-input"
              type="number"
              step="any"
              value={state.extinction_coefficient}
              onChange={(e) => update('extinction_coefficient', e.target.value)}
              placeholder="e.g. 6.3"
              aria-label="Extinction coefficient"
            />
            <small>莫耳消光係數（L/(mol·cm)），由試劑和待測物的光學特性決定。可從試劑廠規格書取得。</small>
          </div>
          <div className="skyla-form-field">
            <label>Concentration</label>
            <input
              className="skyla-input"
              type="number"
              step="any"
              value={state.concentration}
              onChange={(e) => update('concentration', e.target.value)}
              placeholder="e.g. 5.0"
              aria-label="Concentration"
            />
            <small>評估點的待測物濃度，用於計算該濃度下的 Beer-Lambert 預期 OD。</small>
          </div>
          <div className="skyla-form-field">
            <label>Path Length Tolerance (mm)</label>
            <input
              className="skyla-input"
              type="number"
              step="any"
              value={state.path_length_tolerance}
              onChange={(e) => update('path_length_tolerance', e.target.value)}
              placeholder="e.g. 0.1"
              aria-label="Path length tolerance in millimeters"
            />
            <small>光徑製造公差（±mm）。不確定性 = (公差/標稱光徑) × 100%。如 ±0.1mm / 10mm = 1%。</small>
          </div>
        </div>
      </div>

      {/* Temperature Variation */}
      <div className="skyla-card">
        <h4 className="skyla-section-title">Temperature Variation</h4>
        <p style={{ margin: '0 0 0.75rem 0', fontSize: '0.75rem', color: '#6b7280', lineHeight: '1.5' }}>
          溫度變化會影響試劑反應速率和光學元件特性，造成 OD 基線漂移。系統計算每°C 的 OD 漂移量，再轉換為濃度誤差百分比。
        </p>
        <div className="skyla-form-grid">
          <div className="skyla-form-field">
            <label>Temp Range Min (°C)</label>
            <input
              className="skyla-input"
              type="number"
              step="any"
              value={state.temp_range_min}
              onChange={(e) => update('temp_range_min', e.target.value)}
              placeholder="e.g. 20"
              aria-label="Temperature range minimum in Celsius"
            />
            <small>儀器運作環境的最低溫度。實驗室典型範圍 20–25°C。</small>
          </div>
          <div className="skyla-form-field">
            <label>Temp Range Max (°C)</label>
            <input
              className="skyla-input"
              type="number"
              step="any"
              value={state.temp_range_max}
              onChange={(e) => update('temp_range_max', e.target.value)}
              placeholder="e.g. 37"
              aria-label="Temperature range maximum in Celsius"
            />
            <small>儀器運作環境的最高溫度。反應溫度通常為 37°C（恆溫槽），環境可能 20–30°C。</small>
          </div>
          <div className="skyla-form-field">
            <label>Temperature Coefficient (optional)</label>
            <input
              className="skyla-input"
              type="number"
              step="any"
              value={state.temperature_coefficient}
              onChange={(e) => update('temperature_coefficient', e.target.value)}
              placeholder="e.g. 0.002"
              aria-label="Temperature coefficient"
            />
            <small>每°C 的 OD 漂移係數（OD/°C）。典型值 0.001–0.005。未填則使用預設 0.002。</small>
          </div>
        </div>
      </div>

      {/* Reagent Stability */}
      <div className="skyla-card">
        <h4 className="skyla-section-title">Reagent Stability</h4>
        <p style={{ margin: '0 0 0.75rem 0', fontSize: '0.75rem', color: '#6b7280', lineHeight: '1.5' }}>
          試劑隨時間劣化會導致空白值（blank OD）漂移，累積的漂移量直接加入 TAE。計算公式：最大 OD 漂移 = 每日漂移率 × 穩定天數。
        </p>
        <div className="skyla-form-grid">
          <div className="skyla-form-field">
            <label>Stability Period (days)</label>
            <input
              className="skyla-input"
              type="number"
              step="any"
              value={state.stability_period_days}
              onChange={(e) => update('stability_period_days', e.target.value)}
              placeholder="e.g. 30"
              aria-label="Stability period in days"
            />
            <small>試劑開封後的有效使用天數。廠商規格常標示 14–90 天。天數越長，累積漂移越大。</small>
          </div>
          <div className="skyla-form-field">
            <label>Drift Rate per Day (OD/day)</label>
            <input
              className="skyla-input"
              type="number"
              step="any"
              value={state.drift_rate_per_day}
              onChange={(e) => update('drift_rate_per_day', e.target.value)}
              placeholder="e.g. 0.001"
              aria-label="Drift rate per day"
            />
            <small>試劑每天的 OD 基線漂移量（絕對值）。典型值 0.0005–0.005 OD/day。可從穩定性測試數據取得。</small>
          </div>
        </div>
      </div>

      {/* Matrix Effects */}
      <div className="skyla-card">
        <h4 className="skyla-section-title">Matrix Effects</h4>
        <p style={{ margin: '0 0 0.75rem 0', fontSize: '0.75rem', color: '#6b7280', lineHeight: '1.5' }}>
          樣本基質（血清中的蛋白質、脂血、溶血等）會干擾光學量測，產生與參考方法之間的系統性偏差。通常以與參考方法比對的偏差百分比(% bias)表示。
        </p>
        <div className="skyla-form-grid">
          <div className="skyla-form-field">
            <label>Bias Percentage (%)</label>
            <input
              className="skyla-input"
              type="number"
              step="any"
              value={state.bias_percentage}
              onChange={(e) => update('bias_percentage', e.target.value)}
              placeholder="e.g. 2.5"
              aria-label="Matrix effects bias percentage"
            />
            <small>與參考方法比對的系統性偏差百分比。典型值 1–5%。來源：方法比對研究、廠商驗證報告、或文獻數據。脂血/溶血樣本偏差通常更大。</small>
          </div>
        </div>
      </div>
    </section>
  );
}

// =============================================================================
// Sub-component: SensitivityTable
// =============================================================================

interface SensitivityTableProps {
  factors: FactorContribution[];
}

const sensitivityColumns: ColumnDef<FactorContribution>[] = [
  {
    key: 'factor',
    header: 'Factor',
    sortable: true,
    accessor: (row) => FACTOR_LABELS[row.factor] ?? row.factor,
    render: (row) => FACTOR_LABELS[row.factor] ?? row.factor,
  },
  {
    key: 'uncertainty_percent',
    header: 'Uncertainty %',
    sortable: true,
    align: 'right',
    accessor: (row) => row.uncertainty_percent,
    render: (row) => row.uncertainty_percent.toFixed(3),
  },
  {
    key: 'rank',
    header: 'Rank',
    sortable: true,
    align: 'center',
    accessor: (row) => row.rank,
    render: (row) => `#${row.rank}`,
  },
  {
    key: 'most_affected_range',
    header: 'Affected Range',
    sortable: false,
    render: (row) =>
      row.most_affected_range
        ? `${row.most_affected_range[0]} – ${row.most_affected_range[1]}`
        : '—',
  },
];

function SensitivityTable({ factors }: SensitivityTableProps) {
  const computed = factors.filter((f) => f.status === 'computed');

  if (computed.length === 0) {
    return <p style={{ color: '#6b7280', fontStyle: 'italic' }}>No computed factors to display.</p>;
  }

  return (
    <SortableTable<FactorContribution>
      columns={sensitivityColumns}
      data={computed}
      getRowKey={(row) => row.factor}
      caption="Sensitivity Analysis — Ranked Factors"
    />
  );
}

// =============================================================================
// Sub-component: UncertaintyBudgetSummary
// =============================================================================

interface UncertaintyBudgetSummaryProps {
  budget: UncertaintyBudget;
}

function UncertaintyBudgetSummary({ budget }: UncertaintyBudgetSummaryProps) {
  return (
    <section aria-labelledby="budget-summary-heading" className="skyla-card">
      <h3 id="budget-summary-heading" className="skyla-section-title">Uncertainty Budget Summary</h3>

      {/* Combined uncertainty — large display */}
      <div className="skyla-alert-info" style={{ display: 'flex', alignItems: 'baseline', gap: '0.5rem', margin: '1rem 0', padding: '1.25rem' }}>
        <span style={{ fontSize: '2rem', fontWeight: 700, color: '#1e40af' }}>
          {budget.combined_uncertainty_percent.toFixed(3)}%
        </span>
        <span style={{ fontSize: '0.875rem', color: '#3b82f6' }}>
          Combined RSS Uncertainty
        </span>
      </div>

      {/* Sensitivity Table */}
      <SensitivityTable factors={budget.factors} />

      {/* Excluded Factors */}
      {budget.excluded_factors.length > 0 && (
        <div className="skyla-alert-warning" style={{ marginTop: '1rem' }}>
          <h4 style={{ margin: '0 0 0.5rem 0', fontSize: '0.875rem' }}>
            ⚠️ Excluded Factors (missing data)
          </h4>
          <ul style={{ margin: 0, paddingLeft: '1.25rem', fontSize: '0.8125rem' }}>
            {budget.excluded_factors.map((factor) => (
              <li key={factor}>{FACTOR_LABELS[factor] ?? factor}</li>
            ))}
          </ul>
        </div>
      )}

      {/* Warnings */}
      {budget.warnings.length > 0 && (
        <div style={{ marginTop: '1rem' }}>
          {budget.warnings.map((warning, idx) => (
            <div key={idx} className="skyla-alert-error" style={{ display: 'flex', alignItems: 'flex-start', gap: '0.5rem', marginBottom: '0.5rem' }}>
              <span aria-hidden="true">⚠️</span>
              <span style={{ fontSize: '0.8125rem' }}>{warning}</span>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

// =============================================================================
// Main Page Component
// =============================================================================

export function UncertaintyAnalysisPage() {
  // Header inputs
  const [analyte, setAnalyte] = useState('');
  const [species, setSpecies] = useState<Species>('Dog');
  const [curveModel, setCurveModel] = useState<CurveModel>('linear');
  const [coefficients, setCoefficients] = useState('');

  // Factor inputs
  const [factorState, setFactorState] = useState<FactorFormState>(INITIAL_FACTOR_STATE);

  // Results state
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<UncertaintyBudget | null>(null);

  // -------------------------------------------------------------------------
  // Build request from form state
  // -------------------------------------------------------------------------

  const buildFactors = useCallback((): FactorInput[] => {
    const factors: FactorInput[] = [];

    // Wavelength Selection
    const wlOffset = factorState.wavelength_offset ? parseFloat(factorState.wavelength_offset) : null;
    const additionalWl: Record<string, number | string> = {};
    if (factorState.wavelength_sensitivity) {
      additionalWl.sensitivity_per_nm = parseFloat(factorState.wavelength_sensitivity);
    }
    factors.push({
      factor: 'wavelength_selection',
      value: wlOffset,
      unit: 'nm',
      additional_params: additionalWl,
    });

    // Optical Path Length
    const plValue = factorState.path_length_mm ? parseFloat(factorState.path_length_mm) : null;
    const additionalPl: Record<string, number | string> = {};
    if (factorState.extinction_coefficient) {
      additionalPl.extinction_coefficient = parseFloat(factorState.extinction_coefficient);
    }
    if (factorState.concentration) {
      additionalPl.concentration = parseFloat(factorState.concentration);
    }
    if (factorState.path_length_tolerance) {
      additionalPl.path_length_tolerance = parseFloat(factorState.path_length_tolerance);
    }
    factors.push({
      factor: 'optical_path_length',
      value: plValue,
      unit: 'mm',
      additional_params: additionalPl,
    });

    // Temperature Variation
    const tempMin = factorState.temp_range_min ? parseFloat(factorState.temp_range_min) : null;
    const tempMax = factorState.temp_range_max ? parseFloat(factorState.temp_range_max) : null;
    const tempValue = tempMin !== null && tempMax !== null ? tempMax - tempMin : null;
    const additionalTemp: Record<string, number | string> = {};
    if (tempMin !== null) additionalTemp.temp_range_min = tempMin;
    if (tempMax !== null) additionalTemp.temp_range_max = tempMax;
    if (factorState.temperature_coefficient) {
      additionalTemp.temperature_coefficient = parseFloat(factorState.temperature_coefficient);
    }
    factors.push({
      factor: 'temperature_variation',
      value: tempValue,
      unit: '°C',
      additional_params: additionalTemp,
    });

    // Reagent Stability
    const stabilityDays = factorState.stability_period_days
      ? parseFloat(factorState.stability_period_days)
      : null;
    const additionalReagent: Record<string, number | string> = {};
    if (factorState.drift_rate_per_day) {
      additionalReagent.drift_rate_per_day = parseFloat(factorState.drift_rate_per_day);
    }
    factors.push({
      factor: 'reagent_stability',
      value: stabilityDays,
      unit: 'days',
      additional_params: additionalReagent,
    });

    // Matrix Effects
    const biasPercent = factorState.bias_percentage ? parseFloat(factorState.bias_percentage) : null;
    factors.push({
      factor: 'matrix_effects',
      value: biasPercent,
      unit: '%',
      additional_params: {},
    });

    return factors;
  }, [factorState]);

  // -------------------------------------------------------------------------
  // Handle compute
  // -------------------------------------------------------------------------

  const handleCompute = useCallback(async () => {
    setError(null);
    setResult(null);

    // Parse coefficients
    const coeffArr = coefficients
      .split(',')
      .map((s) => s.trim())
      .filter((s) => s !== '')
      .map(Number);

    if (coeffArr.some(isNaN)) {
      setError('Calibration coefficients must be valid numbers separated by commas.');
      return;
    }

    if (!analyte.trim()) {
      setError('Analyte name is required.');
      return;
    }

    const request: UncertaintyRequest = {
      analyte: analyte.trim(),
      species,
      factors: buildFactors(),
      calibration_params: {
        model: curveModel,
        coefficients: coeffArr,
      },
    };

    setLoading(true);
    try {
      const data = await computeUncertainty(request);
      setResult(data);
    } catch (err: unknown) {
      const message =
        err instanceof Error ? err.message : 'Failed to compute uncertainty budget.';
      setError(message);
    } finally {
      setLoading(false);
    }
  }, [analyte, species, curveModel, coefficients, buildFactors]);

  // -------------------------------------------------------------------------
  // Render
  // -------------------------------------------------------------------------

  return (
    <div className="skyla-page">
      <h2>Uncertainty Analysis</h2>
      <p>
        Evaluate influencing factors and compute uncertainty budgets for analyte measurements.
      </p>

      {/* Header Section */}
      <div className="skyla-card">
        <h3 className="skyla-section-title">Analysis Parameters</h3>
        <div className="skyla-form-grid">
          <div className="skyla-form-field">
            <label>Analyte</label>
            <input
              className="skyla-input"
              type="text"
              value={analyte}
              onChange={(e) => setAnalyte(e.target.value)}
              placeholder="e.g. Glucose"
              aria-label="Analyte name"
            />
          </div>

          <div className="skyla-form-field">
            <label>Species</label>
            <select
              className="skyla-select"
              value={species}
              onChange={(e) => setSpecies(e.target.value as Species)}
              aria-label="Species"
            >
              {SPECIES_OPTIONS.map((s) => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>
          </div>

          <div className="skyla-form-field">
            <label>Curve Model</label>
            <select
              className="skyla-select"
              value={curveModel}
              onChange={(e) => setCurveModel(e.target.value as CurveModel)}
              aria-label="Curve model"
            >
              {CURVE_MODELS.map((m) => (
                <option key={m} value={m}>{m}</option>
              ))}
            </select>
          </div>

          <div className="skyla-form-field">
            <label>Calibration Coefficients (comma-separated)</label>
            <input
              className="skyla-input"
              type="text"
              value={coefficients}
              onChange={(e) => setCoefficients(e.target.value)}
              placeholder="e.g. 0.5, 0.01"
              aria-label="Calibration coefficients, comma-separated"
            />
            <small>
              校正曲線方程式的係數，用來將 OD 變化量轉換為濃度誤差。
              • Linear (OD = a×C + b)：輸入 a, b（如 0.05, 0.01）— a 為斜率，b 為截距
              • Logarithmic (OD = a×ln(C) + b)：輸入 a, b — a 為對數靈敏度，b 為基線偏移
              • Quadratic (OD = a×C² + b×C + c)：輸入 a, b, c — 需 3 個值
            </small>
          </div>
        </div>
      </div>

      {/* Factor Inputs */}
      <FactorInputsForm state={factorState} onChange={setFactorState} />

      {/* Compute Button */}
      <div style={{ marginTop: '1.5rem', marginBottom: '1.5rem' }}>
        <button
          className="skyla-btn skyla-btn-primary"
          onClick={handleCompute}
          disabled={loading}
          aria-label="Compute uncertainty budget"
        >
          {loading ? 'Computing...' : 'Compute Uncertainty'}
        </button>
      </div>

      {/* Loading */}
      {loading && <LoadingSpinner message="Computing uncertainty budget..." />}

      {/* Error */}
      {error && <ErrorMessage message={error} onRetry={handleCompute} />}

      {/* Results */}
      {result && <UncertaintyBudgetSummary budget={result} />}
    </div>
  );
}

export default UncertaintyAnalysisPage;
