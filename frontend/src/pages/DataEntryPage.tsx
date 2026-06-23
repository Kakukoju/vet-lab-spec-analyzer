/**
 * Data Entry page — add new analyzer specs and literature entries.
 * Covers Requirements: R6.1, R6.6, R5.1, R5.2, R5.3
 */
import { useState } from 'react';
import { createAnalyzer, createLiterature } from '../api/client';
import { LoadingSpinner } from '../components/shared';
import type {
  AnalyzerCategory,
  AnalyzerSpecCreateRequest,
  DataSource,
  LiteratureEntryCreateRequest,
} from '../types';

// =============================================================================
// Constants
// =============================================================================

const CATEGORY_OPTIONS: AnalyzerCategory[] = ['biochemistry', 'immunology', 'hematology'];
const SPECIES_OPTIONS = ['Dog', 'Cat', 'Horse', 'Avian'] as const;
const DATA_SOURCE_OPTIONS: DataSource[] = ['manufacturer', 'literature'];

type TabType = 'analyzer' | 'literature';

// =============================================================================
// Types
// =============================================================================

interface AnalyteSpecEntry {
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

interface ValidationError {
  field: string;
  message: string;
}

// =============================================================================
// Sub-components: ValidationErrorDisplay
// =============================================================================

interface ValidationErrorDisplayProps {
  errors: ValidationError[];
}

/** Shows list of missing/invalid fields returned from API (422 responses). */
function ValidationErrorDisplay({ errors }: ValidationErrorDisplayProps) {
  if (errors.length === 0) return null;

  return (
    <div
      role="alert"
      aria-label="Validation errors"
      style={{
        padding: '1rem 1.25rem',
        borderRadius: '6px',
        backgroundColor: '#fef2f2',
        border: '1px solid #fecaca',
        marginBottom: '1rem',
      }}
    >
      <h4 style={{ margin: '0 0 0.5rem', color: '#991b1b', fontSize: '0.875rem' }}>
        Please fix the following errors:
      </h4>
      <ul style={{ margin: 0, paddingLeft: '1.25rem', color: '#991b1b', fontSize: '0.8125rem' }}>
        {errors.map((err, idx) => (
          <li key={idx}>
            <strong>{err.field}:</strong> {err.message}
          </li>
        ))}
      </ul>
    </div>
  );
}

// =============================================================================
// Sub-components: SuccessMessage
// =============================================================================

interface SuccessMessageProps {
  message: string;
}

function SuccessMessage({ message }: SuccessMessageProps) {
  return (
    <div
      role="status"
      style={{
        padding: '0.75rem 1rem',
        borderRadius: '6px',
        backgroundColor: '#ecfdf5',
        border: '1px solid #a7f3d0',
        color: '#065f46',
        marginBottom: '1rem',
        fontSize: '0.875rem',
      }}
    >
      ✓ {message}
    </div>
  );
}

// =============================================================================
// Sub-components: AnalyteSpecRow
// =============================================================================

interface AnalyteSpecRowProps {
  entry: AnalyteSpecEntry;
  index: number;
  onChange: (index: number, entry: AnalyteSpecEntry) => void;
  onRemove: (index: number) => void;
}

function AnalyteSpecRow({ entry, index, onChange, onRemove }: AnalyteSpecRowProps) {
  const update = (key: keyof AnalyteSpecEntry, value: unknown) => {
    onChange(index, { ...entry, [key]: value });
  };

  return (
    <fieldset
      style={{
        border: '1px solid #e5e7eb',
        borderRadius: '6px',
        padding: '1rem',
        marginBottom: '0.75rem',
      }}
    >
      <legend style={{ fontSize: '0.8125rem', fontWeight: 600 }}>
        Analyte #{index + 1}
      </legend>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: '0.75rem' }}>
        <div className="form-field">
          <label htmlFor={`analyte-name-${index}`}>Analyte Name</label>
          <input
            id={`analyte-name-${index}`}
            type="text"
            value={entry.analyte_name}
            onChange={(e) => update('analyte_name', e.target.value)}
            required
          />
        </div>
        <div className="form-field">
          <label htmlFor={`analyte-species-${index}`}>Species</label>
          <select
            id={`analyte-species-${index}`}
            value={entry.species}
            onChange={(e) => update('species', e.target.value)}
            required
          >
            {SPECIES_OPTIONS.map((sp) => (
              <option key={sp} value={sp}>{sp}</option>
            ))}
          </select>
        </div>
        <div className="form-field">
          <label htmlFor={`analyte-tae-${index}`}>TAE %</label>
          <input
            id={`analyte-tae-${index}`}
            type="number"
            step="any"
            value={entry.tae_percent}
            onChange={(e) => update('tae_percent', parseFloat(e.target.value) || 0)}
            required
          />
        </div>
        <div className="form-field">
          <label htmlFor={`analyte-lod-${index}`}>LoD</label>
          <input
            id={`analyte-lod-${index}`}
            type="number"
            step="any"
            value={entry.lod}
            onChange={(e) => update('lod', parseFloat(e.target.value) || 0)}
            required
          />
        </div>
        <div className="form-field">
          <label htmlFor={`analyte-range-low-${index}`}>Range Low</label>
          <input
            id={`analyte-range-low-${index}`}
            type="number"
            step="any"
            value={entry.reportable_range_low}
            onChange={(e) => update('reportable_range_low', parseFloat(e.target.value) || 0)}
            required
          />
        </div>
        <div className="form-field">
          <label htmlFor={`analyte-range-high-${index}`}>Range High</label>
          <input
            id={`analyte-range-high-${index}`}
            type="number"
            step="any"
            value={entry.reportable_range_high}
            onChange={(e) => update('reportable_range_high', parseFloat(e.target.value) || 0)}
            required
          />
        </div>
        <div className="form-field">
          <label htmlFor={`analyte-cv-${index}`}>CV % (optional)</label>
          <input
            id={`analyte-cv-${index}`}
            type="number"
            step="any"
            value={entry.cv_percent ?? ''}
            onChange={(e) => update('cv_percent', e.target.value ? parseFloat(e.target.value) : null)}
          />
        </div>
        <div className="form-field">
          <label htmlFor={`analyte-source-${index}`}>Data Source</label>
          <select
            id={`analyte-source-${index}`}
            value={entry.data_source}
            onChange={(e) => update('data_source', e.target.value as DataSource)}
            required
          >
            {DATA_SOURCE_OPTIONS.map((ds) => (
              <option key={ds} value={ds}>{ds}</option>
            ))}
          </select>
        </div>
      </div>
      <button
        type="button"
        onClick={() => onRemove(index)}
        style={{
          marginTop: '0.5rem',
          padding: '0.25rem 0.75rem',
          fontSize: '0.8125rem',
          backgroundColor: '#fee2e2',
          border: '1px solid #fca5a5',
          borderRadius: '4px',
          color: '#b91c1c',
          cursor: 'pointer',
        }}
      >
        Remove Analyte
      </button>
    </fieldset>
  );
}

// =============================================================================
// Sub-components: AnalyzerSpecForm
// =============================================================================

function AnalyzerSpecForm() {
  const [manufacturer, setManufacturer] = useState('');
  const [modelName, setModelName] = useState('');
  const [category, setCategory] = useState<AnalyzerCategory>('biochemistry');
  const [wavelengthNm, setWavelengthNm] = useState<number>(340);
  const [resolutionOd, setResolutionOd] = useState<number>(0.01);
  const [pathLengthMm, setPathLengthMm] = useState<number>(10);
  const [publicationDate, setPublicationDate] = useState('');
  const [analyteSpecs, setAnalyteSpecs] = useState<AnalyteSpecEntry[]>([]);

  const [loading, setLoading] = useState(false);
  const [errors, setErrors] = useState<ValidationError[]>([]);
  const [success, setSuccess] = useState<string | null>(null);

  const emptyAnalyte: AnalyteSpecEntry = {
    analyte_name: '',
    species: 'Dog',
    tae_percent: 0,
    lod: 0,
    loq: null,
    reportable_range_low: 0,
    reportable_range_high: 100,
    cv_percent: null,
    data_source: 'manufacturer',
    uncertainty_note: null,
  };

  const addAnalyte = () => {
    setAnalyteSpecs([...analyteSpecs, { ...emptyAnalyte }]);
  };

  const updateAnalyte = (index: number, entry: AnalyteSpecEntry) => {
    const updated = [...analyteSpecs];
    updated[index] = entry;
    setAnalyteSpecs(updated);
  };

  const removeAnalyte = (index: number) => {
    setAnalyteSpecs(analyteSpecs.filter((_, i) => i !== index));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrors([]);
    setSuccess(null);
    setLoading(true);

    const payload: AnalyzerSpecCreateRequest = {
      manufacturer,
      model_name: modelName,
      category,
      wavelength_nm: wavelengthNm,
      resolution_od: resolutionOd,
      path_length_mm: pathLengthMm,
      publication_date: publicationDate,
      analyte_specs: analyteSpecs,
    };

    try {
      const result = await createAnalyzer(payload);
      setSuccess(`Analyzer "${result.manufacturer} ${result.model_name}" created successfully (ID: ${result.id}).`);
      // Reset form
      setManufacturer('');
      setModelName('');
      setCategory('biochemistry');
      setWavelengthNm(340);
      setResolutionOd(0.01);
      setPathLengthMm(10);
      setPublicationDate('');
      setAnalyteSpecs([]);
    } catch (err: unknown) {
      if (err && typeof err === 'object' && 'response' in err) {
        const axiosErr = err as { response?: { status?: number; data?: { detail?: string | { loc?: string[]; msg: string }[] } } };
        if (axiosErr.response?.status === 422) {
          const detail = axiosErr.response.data?.detail;
          if (Array.isArray(detail)) {
            setErrors(detail.map((d) => ({
              field: d.loc ? d.loc.join(' → ') : 'unknown',
              message: d.msg,
            })));
          } else if (typeof detail === 'string') {
            setErrors([{ field: 'general', message: detail }]);
          }
        } else {
          setErrors([{ field: 'general', message: 'Failed to create analyzer spec.' }]);
        }
      } else {
        setErrors([{ field: 'general', message: 'An unexpected error occurred.' }]);
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <form onSubmit={handleSubmit}>
      <ValidationErrorDisplay errors={errors} />
      {success && <SuccessMessage message={success} />}

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '1rem', marginBottom: '1.5rem' }}>
        <div className="form-field">
          <label htmlFor="az-manufacturer">Manufacturer</label>
          <input id="az-manufacturer" type="text" value={manufacturer} onChange={(e) => setManufacturer(e.target.value)} required />
        </div>
        <div className="form-field">
          <label htmlFor="az-model">Model Name</label>
          <input id="az-model" type="text" value={modelName} onChange={(e) => setModelName(e.target.value)} required />
        </div>
        <div className="form-field">
          <label htmlFor="az-category">Category</label>
          <select id="az-category" value={category} onChange={(e) => setCategory(e.target.value as AnalyzerCategory)} required>
            {CATEGORY_OPTIONS.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
        </div>
        <div className="form-field">
          <label htmlFor="az-wavelength">Wavelength (nm)</label>
          <input id="az-wavelength" type="number" step="any" value={wavelengthNm} onChange={(e) => setWavelengthNm(parseFloat(e.target.value) || 0)} required />
        </div>
        <div className="form-field">
          <label htmlFor="az-resolution">Resolution (OD)</label>
          <input id="az-resolution" type="number" step="any" value={resolutionOd} onChange={(e) => setResolutionOd(parseFloat(e.target.value) || 0)} required />
        </div>
        <div className="form-field">
          <label htmlFor="az-path-length">Path Length (mm)</label>
          <input id="az-path-length" type="number" step="any" value={pathLengthMm} onChange={(e) => setPathLengthMm(parseFloat(e.target.value) || 0)} required />
        </div>
        <div className="form-field">
          <label htmlFor="az-pub-date">Publication Date</label>
          <input id="az-pub-date" type="date" value={publicationDate} onChange={(e) => setPublicationDate(e.target.value)} required />
        </div>
      </div>

      <fieldset style={{ border: '1px solid #d1d5db', borderRadius: '6px', padding: '1rem', marginBottom: '1rem' }}>
        <legend style={{ fontWeight: 600 }}>Analyte Specifications</legend>
        {analyteSpecs.map((entry, idx) => (
          <AnalyteSpecRow
            key={idx}
            entry={entry}
            index={idx}
            onChange={updateAnalyte}
            onRemove={removeAnalyte}
          />
        ))}
        <button
          type="button"
          onClick={addAnalyte}
          style={{
            padding: '0.5rem 1rem',
            fontSize: '0.875rem',
            backgroundColor: '#eff6ff',
            border: '1px solid #93c5fd',
            borderRadius: '4px',
            color: '#1d4ed8',
            cursor: 'pointer',
          }}
        >
          + Add Analyte
        </button>
      </fieldset>

      <button type="submit" disabled={loading}>
        {loading ? 'Creating...' : 'Create Analyzer Spec'}
      </button>
      {loading && <LoadingSpinner size="small" message="Submitting..." />}
    </form>
  );
}

// =============================================================================
// Sub-components: LiteratureEntryForm
// =============================================================================

function LiteratureEntryForm() {
  const [analyteName, setAnalyteName] = useState('');
  const [species, setSpecies] = useState('Dog');
  const [measuredValueLow, setMeasuredValueLow] = useState<string>('');
  const [measuredValueHigh, setMeasuredValueHigh] = useState<string>('');
  const [unit, setUnit] = useState('');
  const [authors, setAuthors] = useState('');
  const [title, setTitle] = useState('');
  const [journal, setJournal] = useState('');
  const [year, setYear] = useState<number>(new Date().getFullYear());
  const [volume, setVolume] = useState('');
  const [pages, setPages] = useState('');
  const [doi, setDoi] = useState('');
  const [sampleSize, setSampleSize] = useState<number>(0);
  const [breedComposition, setBreedComposition] = useState('');
  const [ageRangeMin, setAgeRangeMin] = useState<number>(0);
  const [ageRangeMax, setAgeRangeMax] = useState<number>(0);
  const [ageUnit, setAgeUnit] = useState('years');
  const [sexDistribution, setSexDistribution] = useState('');

  const [loading, setLoading] = useState(false);
  const [errors, setErrors] = useState<ValidationError[]>([]);
  const [success, setSuccess] = useState<string | null>(null);

  const parseJsonField = (value: string): Record<string, number> | null => {
    if (!value.trim()) return null;
    try {
      return JSON.parse(value);
    } catch {
      return null;
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrors([]);
    setSuccess(null);
    setLoading(true);

    const payload: LiteratureEntryCreateRequest = {
      analyte_name: analyteName,
      species,
      measured_value_low: measuredValueLow ? parseFloat(measuredValueLow) : null,
      measured_value_high: measuredValueHigh ? parseFloat(measuredValueHigh) : null,
      unit,
      authors,
      title,
      journal,
      year,
      volume: volume || null,
      pages: pages || null,
      doi: doi || null,
      sample_size: sampleSize,
      breed_composition: parseJsonField(breedComposition),
      age_range_min: ageRangeMin,
      age_range_max: ageRangeMax,
      age_unit: ageUnit,
      sex_distribution: parseJsonField(sexDistribution),
    };

    try {
      const result = await createLiterature(payload);
      setSuccess(`Literature entry for "${result.analyte_name}" (${result.species}) created successfully (ID: ${result.id}).`);
      // Reset form
      setAnalyteName('');
      setSpecies('Dog');
      setMeasuredValueLow('');
      setMeasuredValueHigh('');
      setUnit('');
      setAuthors('');
      setTitle('');
      setJournal('');
      setYear(new Date().getFullYear());
      setVolume('');
      setPages('');
      setDoi('');
      setSampleSize(0);
      setBreedComposition('');
      setAgeRangeMin(0);
      setAgeRangeMax(0);
      setAgeUnit('years');
      setSexDistribution('');
    } catch (err: unknown) {
      if (err && typeof err === 'object' && 'response' in err) {
        const axiosErr = err as { response?: { status?: number; data?: { detail?: string | { loc?: string[]; msg: string }[] } } };
        if (axiosErr.response?.status === 422) {
          const detail = axiosErr.response.data?.detail;
          if (Array.isArray(detail)) {
            setErrors(detail.map((d) => ({
              field: d.loc ? d.loc.join(' → ') : 'unknown',
              message: d.msg,
            })));
          } else if (typeof detail === 'string') {
            setErrors([{ field: 'general', message: detail }]);
          }
        } else {
          setErrors([{ field: 'general', message: 'Failed to create literature entry.' }]);
        }
      } else {
        setErrors([{ field: 'general', message: 'An unexpected error occurred.' }]);
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <form onSubmit={handleSubmit}>
      <ValidationErrorDisplay errors={errors} />
      {success && <SuccessMessage message={success} />}

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '1rem', marginBottom: '1.5rem' }}>
        <div className="form-field">
          <label htmlFor="lit-analyte">Analyte Name</label>
          <input id="lit-analyte" type="text" value={analyteName} onChange={(e) => setAnalyteName(e.target.value)} required />
        </div>
        <div className="form-field">
          <label htmlFor="lit-species">Species</label>
          <select id="lit-species" value={species} onChange={(e) => setSpecies(e.target.value)} required>
            {SPECIES_OPTIONS.map((sp) => <option key={sp} value={sp}>{sp}</option>)}
          </select>
        </div>
        <div className="form-field">
          <label htmlFor="lit-value-low">Measured Value Low</label>
          <input id="lit-value-low" type="number" step="any" value={measuredValueLow} onChange={(e) => setMeasuredValueLow(e.target.value)} />
        </div>
        <div className="form-field">
          <label htmlFor="lit-value-high">Measured Value High</label>
          <input id="lit-value-high" type="number" step="any" value={measuredValueHigh} onChange={(e) => setMeasuredValueHigh(e.target.value)} />
        </div>
        <div className="form-field">
          <label htmlFor="lit-unit">Unit</label>
          <input id="lit-unit" type="text" value={unit} onChange={(e) => setUnit(e.target.value)} required />
        </div>
      </div>

      <fieldset style={{ border: '1px solid #d1d5db', borderRadius: '6px', padding: '1rem', marginBottom: '1.5rem' }}>
        <legend style={{ fontWeight: 600 }}>Citation Details</legend>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '1rem' }}>
          <div className="form-field">
            <label htmlFor="lit-authors">Authors</label>
            <input id="lit-authors" type="text" value={authors} onChange={(e) => setAuthors(e.target.value)} required />
          </div>
          <div className="form-field">
            <label htmlFor="lit-title">Title</label>
            <input id="lit-title" type="text" value={title} onChange={(e) => setTitle(e.target.value)} required />
          </div>
          <div className="form-field">
            <label htmlFor="lit-journal">Journal</label>
            <input id="lit-journal" type="text" value={journal} onChange={(e) => setJournal(e.target.value)} required />
          </div>
          <div className="form-field">
            <label htmlFor="lit-year">Year</label>
            <input id="lit-year" type="number" value={year} onChange={(e) => setYear(parseInt(e.target.value) || 0)} required />
          </div>
          <div className="form-field">
            <label htmlFor="lit-volume">Volume (optional)</label>
            <input id="lit-volume" type="text" value={volume} onChange={(e) => setVolume(e.target.value)} />
          </div>
          <div className="form-field">
            <label htmlFor="lit-pages">Pages (optional)</label>
            <input id="lit-pages" type="text" value={pages} onChange={(e) => setPages(e.target.value)} />
          </div>
          <div className="form-field">
            <label htmlFor="lit-doi">DOI (optional)</label>
            <input id="lit-doi" type="text" value={doi} onChange={(e) => setDoi(e.target.value)} />
          </div>
        </div>
      </fieldset>

      <fieldset style={{ border: '1px solid #d1d5db', borderRadius: '6px', padding: '1rem', marginBottom: '1.5rem' }}>
        <legend style={{ fontWeight: 600 }}>Sample Details</legend>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '1rem' }}>
          <div className="form-field">
            <label htmlFor="lit-sample-size">Sample Size</label>
            <input id="lit-sample-size" type="number" value={sampleSize} onChange={(e) => setSampleSize(parseInt(e.target.value) || 0)} required />
          </div>
          <div className="form-field">
            <label htmlFor="lit-breed">Breed Composition (JSON, optional)</label>
            <input id="lit-breed" type="text" value={breedComposition} onChange={(e) => setBreedComposition(e.target.value)} placeholder='{"Labrador": 0.5, "Beagle": 0.5}' />
          </div>
          <div className="form-field">
            <label htmlFor="lit-age-min">Age Range Min</label>
            <input id="lit-age-min" type="number" step="any" value={ageRangeMin} onChange={(e) => setAgeRangeMin(parseFloat(e.target.value) || 0)} />
          </div>
          <div className="form-field">
            <label htmlFor="lit-age-max">Age Range Max</label>
            <input id="lit-age-max" type="number" step="any" value={ageRangeMax} onChange={(e) => setAgeRangeMax(parseFloat(e.target.value) || 0)} />
          </div>
          <div className="form-field">
            <label htmlFor="lit-age-unit">Age Unit</label>
            <input id="lit-age-unit" type="text" value={ageUnit} onChange={(e) => setAgeUnit(e.target.value)} />
          </div>
          <div className="form-field">
            <label htmlFor="lit-sex">Sex Distribution (JSON, optional)</label>
            <input id="lit-sex" type="text" value={sexDistribution} onChange={(e) => setSexDistribution(e.target.value)} placeholder='{"male": 0.6, "female": 0.4}' />
          </div>
        </div>
      </fieldset>

      <button type="submit" disabled={loading}>
        {loading ? 'Creating...' : 'Create Literature Entry'}
      </button>
      {loading && <LoadingSpinner size="small" message="Submitting..." />}
    </form>
  );
}

// =============================================================================
// Main Page Component
// =============================================================================

export function DataEntryPage() {
  const [activeTab, setActiveTab] = useState<TabType>('analyzer');

  const tabStyle = (tab: TabType): React.CSSProperties => ({
    padding: '0.625rem 1.25rem',
    fontSize: '0.875rem',
    fontWeight: activeTab === tab ? 600 : 400,
    backgroundColor: activeTab === tab ? '#fff' : '#f3f4f6',
    border: '1px solid #d1d5db',
    borderBottom: activeTab === tab ? 'none' : '1px solid #d1d5db',
    borderRadius: '6px 6px 0 0',
    cursor: 'pointer',
    marginRight: '0.25rem',
    position: 'relative',
    bottom: '-1px',
  });

  return (
    <div className="page data-entry-page">
      <h2>Data Entry</h2>
      <p>Add new analyzer specifications and literature entries to the catalog.</p>

      {/* Tab navigation */}
      <div
        role="tablist"
        aria-label="Data entry form tabs"
        style={{ marginBottom: '0', borderBottom: '1px solid #d1d5db' }}
      >
        <button
          role="tab"
          aria-selected={activeTab === 'analyzer'}
          aria-controls="panel-analyzer"
          id="tab-analyzer"
          onClick={() => setActiveTab('analyzer')}
          style={tabStyle('analyzer')}
        >
          Analyzer Spec
        </button>
        <button
          role="tab"
          aria-selected={activeTab === 'literature'}
          aria-controls="panel-literature"
          id="tab-literature"
          onClick={() => setActiveTab('literature')}
          style={tabStyle('literature')}
        >
          Literature Entry
        </button>
      </div>

      {/* Tab panels */}
      <div
        style={{
          border: '1px solid #d1d5db',
          borderTop: 'none',
          borderRadius: '0 0 6px 6px',
          padding: '1.5rem',
        }}
      >
        {activeTab === 'analyzer' && (
          <div
            role="tabpanel"
            id="panel-analyzer"
            aria-labelledby="tab-analyzer"
          >
            <h3 style={{ marginTop: 0 }}>New Analyzer Specification</h3>
            <AnalyzerSpecForm />
          </div>
        )}

        {activeTab === 'literature' && (
          <div
            role="tabpanel"
            id="panel-literature"
            aria-labelledby="tab-literature"
          >
            <h3 style={{ marginTop: 0 }}>New Literature Entry</h3>
            <LiteratureEntryForm />
          </div>
        )}
      </div>
    </div>
  );
}

export default DataEntryPage;
