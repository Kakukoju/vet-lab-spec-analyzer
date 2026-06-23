/**
 * Baseline Calculator page - computes optical baseline specs for analytes.
 * Covers Requirements: R1.1, R1.2, R1.3, R1.5, R1.6, R1.7
 */
import { useState, useEffect } from 'react';
import { computeBaseline, getSpeciesReferences } from '../api/client';
import { LoadingSpinner, ErrorMessage } from '../components/shared';
import type { BaselineRequest, BaselineSpec, CurveModel, Species, SpeciesReference } from '../types';

interface OpticalResolutionInputProps {
  value: number;
  onChange: (value: number) => void;
}

function OpticalResolutionInput({ value, onChange }: OpticalResolutionInputProps) {
  return (
    <div className="skyla-form-field">
      <label htmlFor="optical-resolution">Optical Resolution (OD)</label>
      <input
        id="optical-resolution"
        className="skyla-input"
        type="number"
        min={0.001}
        max={0.1}
        step={0.001}
        value={value}
        onChange={(e) => onChange(parseFloat(e.target.value))}
        aria-describedby="optical-resolution-hint"
        required
      />
      <small id="optical-resolution-hint">Range: 0.001 to 0.1 OD.</small>
    </div>
  );
}

interface SpeciesSelectorProps {
  value: Species;
  onChange: (value: Species) => void;
}

function SpeciesSelector({ value, onChange }: SpeciesSelectorProps) {
  const speciesOptions: Species[] = ['Dog', 'Cat', 'Horse', 'Avian'];

  return (
    <div className="skyla-form-field">
      <label htmlFor="species-select">Species</label>
      <select
        id="species-select"
        className="skyla-select"
        value={value}
        onChange={(e) => onChange(e.target.value as Species)}
        required
      >
        {speciesOptions.map((sp) => (
          <option key={sp} value={sp}>
            {sp}
          </option>
        ))}
      </select>
    </div>
  );
}

interface AnalyteSelectorProps {
  value: string;
  onChange: (value: string) => void;
}

function AnalyteSelector({ value, onChange }: AnalyteSelectorProps) {
  return (
    <div className="skyla-form-field">
      <label htmlFor="analyte-input">Analyte</label>
      <input
        id="analyte-input"
        className="skyla-input"
        type="text"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder="e.g. ALB, BUN, GLU"
        required
      />
    </div>
  );
}

interface CalibrationParamsFormProps {
  slope: number;
  intercept: number;
  quadraticCoefficient: number;
  curveModel: CurveModel;
  clinicalRangeLow: number;
  clinicalRangeHigh: number;
  onSlopeChange: (value: number) => void;
  onInterceptChange: (value: number) => void;
  onQuadraticCoefficientChange: (value: number) => void;
  onCurveModelChange: (value: CurveModel) => void;
  onClinicalRangeLowChange: (value: number) => void;
  onClinicalRangeHighChange: (value: number) => void;
}

function CalibrationParamsForm({
  slope,
  intercept,
  quadraticCoefficient,
  curveModel,
  clinicalRangeLow,
  clinicalRangeHigh,
  onSlopeChange,
  onInterceptChange,
  onQuadraticCoefficientChange,
  onCurveModelChange,
  onClinicalRangeLowChange,
  onClinicalRangeHighChange,
}: CalibrationParamsFormProps) {
  const curveModels: CurveModel[] = ['linear', 'quadratic', 'logarithmic'];

  return (
    <fieldset className="calibration-params-form">
      <legend>Calibration Parameters</legend>

      <div className="skyla-form-field">
        <label htmlFor="curve-model-select">Curve Model</label>
        <select
          id="curve-model-select"
          className="skyla-select"
          value={curveModel}
          onChange={(e) => onCurveModelChange(e.target.value as CurveModel)}
          required
        >
          {curveModels.map((model) => (
            <option key={model} value={model}>
              {model}
            </option>
          ))}
        </select>
        <small>
          Calibration follows <strong>Conc = f(OD)</strong>. Linear:
          <code> Conc = a*OD + b </code>. Logarithmic:
          <code> Conc = a*ln(OD) + b </code>. Quadratic:
          <code> Conc = a*OD^2 + b*OD + c </code>.
        </small>
      </div>

      {curveModel === 'quadratic' && (
        <div className="skyla-form-field">
          <label htmlFor="calibration-quadratic-coefficient">Quadratic Term (a)</label>
          <input
            id="calibration-quadratic-coefficient"
            className="skyla-input"
            type="number"
            step="any"
            value={quadraticCoefficient}
            onChange={(e) => onQuadraticCoefficientChange(parseFloat(e.target.value))}
            required
          />
          <small>Coefficient on the OD^2 term.</small>
        </div>
      )}

      <div className="skyla-form-field">
        <label htmlFor="calibration-slope">
          {curveModel === 'quadratic' ? 'Linear Term (b)' : 'Calibration Slope (a)'}
        </label>
        <input
          id="calibration-slope"
          className="skyla-input"
          type="number"
          step="any"
          value={slope}
          onChange={(e) => onSlopeChange(parseFloat(e.target.value))}
          required
        />
        <small>
          {curveModel === 'quadratic'
            ? 'Coefficient on the OD term in Conc = a*OD^2 + b*OD + c.'
            : 'Primary coefficient in the direct concentration-vs-OD calibration.'}
        </small>
      </div>

      <div className="skyla-form-field">
        <label htmlFor="calibration-intercept">
          {curveModel === 'quadratic' ? 'Constant Term (c)' : 'Calibration Intercept (b)'}
        </label>
        <input
          id="calibration-intercept"
          className="skyla-input"
          type="number"
          step="any"
          value={intercept}
          onChange={(e) => onInterceptChange(parseFloat(e.target.value))}
          required
        />
        <small>Concentration predicted when OD is zero.</small>
      </div>

      <div className="skyla-form-grid">
        <div className="skyla-form-field">
          <label htmlFor="clinical-range-low">Clinical Range Low</label>
          <input
            id="clinical-range-low"
            className="skyla-input"
            type="number"
            step="any"
            value={clinicalRangeLow}
            onChange={(e) => onClinicalRangeLowChange(parseFloat(e.target.value))}
            required
          />
        </div>

        <div className="skyla-form-field">
          <label htmlFor="clinical-range-high">Clinical Range High</label>
          <input
            id="clinical-range-high"
            className="skyla-input"
            type="number"
            step="any"
            value={clinicalRangeHigh}
            onChange={(e) => onClinicalRangeHighChange(parseFloat(e.target.value))}
            required
          />
        </div>
      </div>
    </fieldset>
  );
}

function BaselineResultTable({ result }: { result: BaselineSpec }) {
  return (
    <div className="skyla-card">
      <h3 className="skyla-section-title">Computed Baseline Specification</h3>
      <table className="skyla-table">
        <thead>
          <tr>
            <th>Metric</th>
            <th>Value</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td>Effective Slope (dConc/dOD)</td>
            <td>{result.minimum_slope}</td>
          </tr>
          <tr>
            <td>LoD (Limit of Detection)</td>
            <td>{result.lod}</td>
          </tr>
          <tr>
            <td>Max Concentration</td>
            <td>{result.max_concentration}</td>
          </tr>
          <tr>
            <td>Reportable Range</td>
            <td>
              {result.reportable_range[0]} - {result.reportable_range[1]}
            </td>
          </tr>
          <tr>
            <td>Min TAE %</td>
            <td>{result.min_tae_percent}%</td>
          </tr>
          <tr>
            <td>Curve Model</td>
            <td>{result.curve_model}</td>
          </tr>
        </tbody>
      </table>
    </div>
  );
}

function LowSlopeWarning({ analyte }: { analyte: string }) {
  return (
    <div className="skyla-alert-warning" role="alert">
      <strong>Low Slope Warning:</strong> The computed effective slope for{' '}
      <em>{analyte}</em> is below the current threshold. Review whether this OD range
      provides enough concentration separation for your assay.
    </div>
  );
}

function TeaComplianceIndicator({
  minTaePercent,
  speciesRef,
}: {
  minTaePercent: number;
  speciesRef: SpeciesReference | null;
}) {
  if (!speciesRef || speciesRef.clinical_tea_goal == null) {
    return (
      <div className="skyla-alert-info">
        <strong>Clinical TEa Compliance:</strong> No clinical TEa goal available for this analyte/species.
      </div>
    );
  }

  const teaGoal = speciesRef.clinical_tea_goal;
  const meets = minTaePercent <= teaGoal;
  const difference = minTaePercent - teaGoal;

  return (
    <div>
      <div role="status" className={meets ? 'skyla-alert-success' : 'skyla-alert-error'}>
        {meets ? (
          <span>
            <strong>Meets clinical requirement</strong> - Computed TAE ({minTaePercent.toFixed(2)}%) is within the TEa goal ({teaGoal}%).
            {' '}[Source: {speciesRef.tea_source ?? 'N/A'}]
          </span>
        ) : (
          <span>
            <strong>Exceeds clinical TEa goal</strong> - Computed TAE ({minTaePercent.toFixed(2)}%) exceeds the TEa goal ({teaGoal}%) by {difference.toFixed(2)}%.
            {' '}[Source: {speciesRef.tea_source ?? 'N/A'}]
          </span>
        )}
      </div>
      {speciesRef.optimal_wavelength_nm != null && (
        <div className="skyla-alert-info" style={{ marginTop: '0.5rem' }}>
          <strong>Optimal Wavelength:</strong> {speciesRef.optimal_wavelength_nm} nm
        </div>
      )}
    </div>
  );
}

export function BaselineCalculatorPage() {
  const [opticalResolution, setOpticalResolution] = useState<number>(0.01);
  const [species, setSpecies] = useState<Species>('Dog');
  const [analyte, setAnalyte] = useState<string>('');
  const [curveModel, setCurveModel] = useState<CurveModel>('linear');
  const [calibrationSlope, setCalibrationSlope] = useState<number>(0.05);
  const [calibrationIntercept, setCalibrationIntercept] = useState<number>(0);
  const [calibrationQuadraticCoefficient, setCalibrationQuadraticCoefficient] = useState<number>(0);
  const [clinicalRangeLow, setClinicalRangeLow] = useState<number>(0);
  const [clinicalRangeHigh, setClinicalRangeHigh] = useState<number>(100);

  const [result, setResult] = useState<BaselineSpec | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [speciesRef, setSpeciesRef] = useState<SpeciesReference | null>(null);

  useEffect(() => {
    if (!analyte.trim() || !species) return;

    let cancelled = false;
    (async () => {
      try {
        const refData = await getSpeciesReferences(species, analyte.trim());
        if (cancelled) return;
        const ref = Array.isArray(refData) ? refData[0] : refData;
        if (ref && ref.available) {
          setClinicalRangeLow(ref.clinical_range_low);
          setClinicalRangeHigh(ref.clinical_range_high);
        }
      } catch {
        // User can still type manually.
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [species, analyte]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setResult(null);
    setSpeciesRef(null);
    setLoading(true);

    const request: BaselineRequest = {
      optical_resolution: opticalResolution,
      analyte,
      species,
      calibration_slope: calibrationSlope,
      calibration_intercept: calibrationIntercept,
      calibration_quadratic_coefficient:
        curveModel === 'quadratic' ? calibrationQuadraticCoefficient : null,
      curve_model: curveModel,
      clinical_range_low: clinicalRangeLow,
      clinical_range_high: clinicalRangeHigh,
    };

    try {
      const data = await computeBaseline(request);
      setResult(data);
      try {
        const refData = await getSpeciesReferences(species, analyte);
        if (Array.isArray(refData)) {
          setSpeciesRef(refData.length > 0 ? refData[0] : null);
        } else {
          setSpeciesRef(refData.available ? refData : null);
        }
      } catch {
        setSpeciesRef(null);
      }
    } catch (err: unknown) {
      if (err && typeof err === 'object' && 'response' in err) {
        const axiosErr = err as { response?: { data?: { detail?: string | { msg: string }[] } } };
        const detail = axiosErr.response?.data?.detail;
        if (typeof detail === 'string') {
          setError(detail);
        } else if (Array.isArray(detail)) {
          setError(detail.map((d) => d.msg).join('; '));
        } else {
          setError('Computation failed. Please check your inputs.');
        }
      } else {
        setError('An unexpected error occurred. Please try again.');
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="skyla-page">
      <h2>Baseline Calculator</h2>
      <p>Compute baseline specifications using a direct calibration rule of Conc = f(OD).</p>

      <div className="skyla-card">
        <form onSubmit={handleSubmit}>
          <div className="skyla-form-grid">
            <OpticalResolutionInput value={opticalResolution} onChange={setOpticalResolution} />
            <SpeciesSelector value={species} onChange={setSpecies} />
            <AnalyteSelector value={analyte} onChange={setAnalyte} />
          </div>

          <CalibrationParamsForm
            slope={calibrationSlope}
            intercept={calibrationIntercept}
            quadraticCoefficient={calibrationQuadraticCoefficient}
            curveModel={curveModel}
            clinicalRangeLow={clinicalRangeLow}
            clinicalRangeHigh={clinicalRangeHigh}
            onSlopeChange={setCalibrationSlope}
            onInterceptChange={setCalibrationIntercept}
            onQuadraticCoefficientChange={setCalibrationQuadraticCoefficient}
            onCurveModelChange={setCurveModel}
            onClinicalRangeLowChange={setClinicalRangeLow}
            onClinicalRangeHighChange={setClinicalRangeHigh}
          />

          <div style={{ marginTop: '1rem' }}>
            <button className="skyla-btn skyla-btn-primary" type="submit" disabled={loading || !analyte.trim()}>
              Compute Baseline
            </button>
          </div>
        </form>
      </div>

      {loading && <LoadingSpinner message="Computing baseline specifications..." />}
      {error && <ErrorMessage message={error} title="Validation Error" />}

      {result && (
        <section aria-label="Baseline computation results">
          <BaselineResultTable result={result} />
          {result.flag_low_slope && <LowSlopeWarning analyte={result.analyte} />}
          <TeaComplianceIndicator minTaePercent={result.min_tae_percent} speciesRef={speciesRef} />
        </section>
      )}
    </div>
  );
}

export default BaselineCalculatorPage;
