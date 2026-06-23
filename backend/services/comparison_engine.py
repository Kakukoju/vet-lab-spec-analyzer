"""Comparison Engine for cross-model and cross-species specification comparison.

Implements the ComparisonEngine logic per the design document:
- Side-by-side comparison tables (max 10 models)
- Shared analyte discovery across selected models
- TAE exceedance flagging with numeric difference and contributing factors
- Optional Baseline_Spec inclusion as a comparison column
- Table formatting and export (CSV, PDF)

Requirements: R5.5, R5.6, R5.7, R5.8, R7.1, R7.2, R7.3, R7.4, R7.5, R7.6, R7.7
"""

import csv
import io
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from backend.config import MAX_COMPARISON_MODELS, MIN_COMPARISON_MODELS
from backend.models.analyzer_spec import AnalyzerSpec
from backend.models.analyte_spec import AnalyteSpec, Species


# =============================================================================
# Data Classes
# =============================================================================


@dataclass
class ComparisonRow:
    """A single row of comparison data for one analyte from one analyzer."""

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
    uncertainty_notes: list[str] = field(default_factory=list)


@dataclass
class TaeWarning:
    """Warning when user TAE exceeds a reference analyzer's TAE."""

    analyte: str
    baseline_tae: float
    reference_tae: float
    difference: float
    top_influencing_factors: list[str] = field(default_factory=list)


@dataclass
class ComparisonTable:
    """Side-by-side comparison table structure."""

    columns: list[str]  # Analyzer model names (+ "Baseline_Spec" if included)
    rows: dict[str, dict[str, ComparisonRow]]  # analyte -> {model_name: ComparisonRow}
    footnotes: list[str] = field(default_factory=list)
    warnings: list[TaeWarning] = field(default_factory=list)


@dataclass
class NoSharedAnalytesResult:
    """Returned when no shared analytes exist across selected models."""

    message: str
    analytes_per_model: dict[str, list[str]]  # model_name -> available analytes


@dataclass
class ExportOptions:
    """Options controlling table export format and content."""

    format: str  # "csv" | "pdf"
    include_citations: bool = True
    include_uncertainty_notes: bool = True
    include_computation_params: bool = True


# =============================================================================
# Exceptions
# =============================================================================


class ComparisonError(Exception):
    """Raised when comparison parameters are invalid."""

    def __init__(self, message: str):
        self.message = message
        super().__init__(self.message)


# =============================================================================
# Comparison Engine Functions
# =============================================================================


def find_shared_analytes(
    session: Session,
    model_ids: list[int],
    species: str | None = None,
) -> list[str]:
    """Find analytes common across all selected analyzer models.

    Args:
        session: SQLAlchemy database session.
        model_ids: List of AnalyzerSpec IDs to compare.
        species: Optional species filter. If provided, only considers
                 analytes matching this species.

    Returns:
        Sorted list of analyte names shared across ALL selected models.
        Returns empty list if no shared analytes exist.
    """
    if not model_ids:
        return []

    analyte_sets: list[set[str]] = []

    for model_id in model_ids:
        query = session.query(AnalyteSpec.analyte_name).filter(
            AnalyteSpec.analyzer_id == model_id
        )
        if species:
            try:
                species_enum = Species(species)
                query = query.filter(AnalyteSpec.species == species_enum)
            except ValueError:
                pass  # Invalid species, skip filter

        analyte_names = {row[0] for row in query.all()}
        analyte_sets.append(analyte_names)

    if not analyte_sets:
        return []

    # Intersection of all sets = shared analytes
    shared = analyte_sets[0]
    for s in analyte_sets[1:]:
        shared = shared.intersection(s)

    return sorted(shared)


def _get_analytes_per_model(
    session: Session,
    model_ids: list[int],
    species: str | None = None,
) -> dict[str, list[str]]:
    """Get available analytes for each model, keyed by model display name.

    Args:
        session: SQLAlchemy database session.
        model_ids: List of AnalyzerSpec IDs.
        species: Optional species filter.

    Returns:
        Dictionary mapping model display name to sorted list of analyte names.
    """
    result: dict[str, list[str]] = {}

    for model_id in model_ids:
        analyzer = session.query(AnalyzerSpec).filter(AnalyzerSpec.id == model_id).first()
        if analyzer is None:
            continue

        display_name = f"{analyzer.manufacturer} {analyzer.model_name}"

        query = session.query(AnalyteSpec.analyte_name).filter(
            AnalyteSpec.analyzer_id == model_id
        )
        if species:
            try:
                species_enum = Species(species)
                query = query.filter(AnalyteSpec.species == species_enum)
            except ValueError:
                pass

        analyte_names = sorted({row[0] for row in query.all()})
        result[display_name] = analyte_names

    return result


def _build_comparison_row(analyte_spec: AnalyteSpec) -> ComparisonRow:
    """Build a ComparisonRow from an AnalyteSpec ORM instance.

    Args:
        analyte_spec: The AnalyteSpec record.

    Returns:
        A ComparisonRow dataclass instance.
    """
    uncertainty_notes = []
    if analyte_spec.uncertainty_note:
        uncertainty_notes.append(analyte_spec.uncertainty_note)

    return ComparisonRow(
        analyte=analyte_spec.analyte_name,
        species=analyte_spec.species.value if isinstance(analyte_spec.species, Species) else str(analyte_spec.species),
        curve_model="",  # Not stored in AnalyteSpec; populated from baseline if available
        minimum_slope=None,  # Not stored in AnalyteSpec; populated from baseline if available
        lod=analyte_spec.lod,
        loq=analyte_spec.loq,
        reportable_range=(analyte_spec.reportable_range_low, analyte_spec.reportable_range_high),
        tae_percent=analyte_spec.tae_percent,
        cv_percent=analyte_spec.cv_percent,
        data_source=analyte_spec.data_source.value if hasattr(analyte_spec.data_source, 'value') else str(analyte_spec.data_source),
        uncertainty_notes=uncertainty_notes,
    )


def _build_baseline_row(
    analyte: str,
    species: str,
    baseline_spec: dict,
) -> ComparisonRow:
    """Build a ComparisonRow from a baseline_spec dictionary.

    The baseline_spec dict is expected to contain keys matching BaselineSpec fields:
    - analyte, species, minimum_slope, lod, reportable_range, min_tae_percent,
      curve_model, etc.

    Args:
        analyte: The analyte name.
        species: The species name.
        baseline_spec: Dictionary with baseline spec data.

    Returns:
        A ComparisonRow representing the baseline.
    """
    reportable_range = baseline_spec.get("reportable_range")
    if isinstance(reportable_range, (list, tuple)) and len(reportable_range) == 2:
        reportable_range = (float(reportable_range[0]), float(reportable_range[1]))
    else:
        reportable_range = None

    return ComparisonRow(
        analyte=analyte,
        species=species,
        curve_model=baseline_spec.get("curve_model", ""),
        minimum_slope=baseline_spec.get("minimum_slope"),
        lod=baseline_spec.get("lod"),
        loq=baseline_spec.get("loq"),
        reportable_range=reportable_range,
        tae_percent=baseline_spec.get("min_tae_percent") or baseline_spec.get("tae_percent"),
        cv_percent=baseline_spec.get("cv_percent"),
        data_source="baseline",
        uncertainty_notes=[],
    )


def compare_analyzers(
    session: Session,
    model_ids: list[int],
    species: str | None = None,
    analytes: list[str] | None = None,
    include_baseline: bool = False,
    baseline_spec: dict | None = None,
) -> ComparisonTable | NoSharedAnalytesResult:
    """Generate a side-by-side comparison table for selected analyzer models.

    Compares metrics (TAE, LoD, LoQ, Reportable_Range, CV%) for shared analytes
    across 2–10 selected models. Optionally includes a Baseline_Spec column.

    Args:
        session: SQLAlchemy database session.
        model_ids: List of AnalyzerSpec IDs (2–10 items).
        species: Optional species filter (Dog, Cat, Horse, Avian).
        analytes: Optional list of analyte names to restrict comparison.
        include_baseline: Whether to include baseline spec as a column.
        baseline_spec: Dictionary containing baseline spec data when
                       include_baseline is True.

    Returns:
        ComparisonTable if shared analytes exist, or NoSharedAnalytesResult
        if no common analytes are found.

    Raises:
        ComparisonError: If model_ids count is outside [2, 10] range or
                         if model_ids reference non-existent analyzers.
    """
    # Validate model count (R5.5: max 10)
    if len(model_ids) < MIN_COMPARISON_MODELS:
        raise ComparisonError(
            f"At least {MIN_COMPARISON_MODELS} models must be selected for comparison. "
            f"Got {len(model_ids)}."
        )
    if len(model_ids) > MAX_COMPARISON_MODELS:
        raise ComparisonError(
            f"Maximum {MAX_COMPARISON_MODELS} models can be compared at once. "
            f"Got {len(model_ids)}."
        )

    # Validate that all model_ids exist
    existing_ids = {
        row[0]
        for row in session.query(AnalyzerSpec.id)
        .filter(AnalyzerSpec.id.in_(model_ids))
        .all()
    }
    missing_ids = set(model_ids) - existing_ids
    if missing_ids:
        raise ComparisonError(
            f"Analyzer model IDs not found: {sorted(missing_ids)}"
        )

    # Find shared analytes
    shared = find_shared_analytes(session, model_ids, species)

    # Apply analyte filter if specified
    if analytes:
        shared = [a for a in shared if a in analytes]

    # Handle no shared analytes (R5.6)
    if not shared:
        analytes_per_model = _get_analytes_per_model(session, model_ids, species)
        return NoSharedAnalytesResult(
            message=(
                "No common analytes were found among the selected models. "
                "Below are the analytes available in each selected model."
            ),
            analytes_per_model=analytes_per_model,
        )

    # Build column names
    columns: list[str] = []
    model_map: dict[str, int] = {}  # display_name -> model_id

    for model_id in model_ids:
        analyzer = session.query(AnalyzerSpec).filter(AnalyzerSpec.id == model_id).first()
        if analyzer:
            display_name = f"{analyzer.manufacturer} {analyzer.model_name}"
            columns.append(display_name)
            model_map[display_name] = model_id

    if include_baseline and baseline_spec is not None:
        columns.append("Baseline_Spec")

    # Build comparison rows for each shared analyte
    rows: dict[str, dict[str, ComparisonRow]] = {}
    footnotes: list[str] = []
    footnote_set: set[str] = set()  # Deduplicate footnotes
    warnings: list[TaeWarning] = []

    for analyte_name in shared:
        rows[analyte_name] = {}

        for display_name, model_id in model_map.items():
            # Query the analyte spec for this model
            query = session.query(AnalyteSpec).filter(
                AnalyteSpec.analyzer_id == model_id,
                AnalyteSpec.analyte_name == analyte_name,
            )
            if species:
                try:
                    species_enum = Species(species)
                    query = query.filter(AnalyteSpec.species == species_enum)
                except ValueError:
                    pass

            analyte_spec = query.first()
            if analyte_spec:
                row = _build_comparison_row(analyte_spec)
                rows[analyte_name][display_name] = row

                # Collect footnotes from data source and uncertainty notes
                source_footnote = f"{display_name}: {analyte_spec.data_source.value} data"
                if source_footnote not in footnote_set:
                    footnote_set.add(source_footnote)
                    footnotes.append(source_footnote)

                if analyte_spec.uncertainty_note:
                    note_footnote = f"{display_name} ({analyte_name}): {analyte_spec.uncertainty_note}"
                    if note_footnote not in footnote_set:
                        footnote_set.add(note_footnote)
                        footnotes.append(note_footnote)

        # Include baseline spec column (R5.7)
        if include_baseline and baseline_spec is not None:
            baseline_species = species or baseline_spec.get("species", "")
            baseline_row = _build_baseline_row(analyte_name, baseline_species, baseline_spec)
            rows[analyte_name]["Baseline_Spec"] = baseline_row

            # Check TAE exceedance (R5.8)
            baseline_tae = baseline_row.tae_percent
            if baseline_tae is not None:
                for display_name in model_map:
                    ref_row = rows[analyte_name].get(display_name)
                    if ref_row and ref_row.tae_percent is not None:
                        warning = check_tae_exceedance(
                            baseline_tae=baseline_tae,
                            reference_tae=ref_row.tae_percent,
                            analyte=analyte_name,
                            influencing_factors=baseline_spec.get("influencing_factors", []),
                        )
                        if warning is not None:
                            warnings.append(warning)

    return ComparisonTable(
        columns=columns,
        rows=rows,
        footnotes=footnotes,
        warnings=warnings,
    )


def check_tae_exceedance(
    baseline_tae: float,
    reference_tae: float,
    analyte: str,
    influencing_factors: list | None = None,
) -> TaeWarning | None:
    """Check if baseline TAE exceeds reference TAE and flag the analyte.

    Per R5.8: visually mark the analyte with a warning indicator when user's
    Baseline_Spec TAE exceeds a reference analyzer's TAE for the same analyte.
    Shows numeric difference and top contributing influencing factors.

    Args:
        baseline_tae: The user's computed baseline TAE percentage.
        reference_tae: The reference analyzer's TAE percentage.
        analyte: The analyte name being compared.
        influencing_factors: List of influencing factor entries. Each entry
            can be a dict with 'factor' and 'uncertainty_percent' keys,
            a string factor name, or an object with .factor and
            .uncertainty_percent attributes.

    Returns:
        TaeWarning if baseline_tae > reference_tae, None otherwise.
    """
    if baseline_tae <= reference_tae:
        return None

    difference = round(baseline_tae - reference_tae, 4)

    # Extract top contributing factors (up to 3)
    top_factors: list[str] = []
    if influencing_factors:
        # Sort by contribution magnitude (highest first) and take top 3
        factor_contributions: list[tuple[str, float]] = []

        for factor_entry in influencing_factors:
            if isinstance(factor_entry, dict):
                factor_name = factor_entry.get("factor", str(factor_entry))
                contribution = factor_entry.get("uncertainty_percent", 0.0)
            elif hasattr(factor_entry, "factor") and hasattr(factor_entry, "uncertainty_percent"):
                factor_name = str(factor_entry.factor)
                contribution = float(factor_entry.uncertainty_percent)
            else:
                factor_name = str(factor_entry)
                contribution = 0.0

            factor_contributions.append((factor_name, contribution))

        # Sort by contribution descending, take top 3
        factor_contributions.sort(key=lambda x: x[1], reverse=True)
        top_factors = [name for name, _ in factor_contributions[:3]]

    return TaeWarning(
        analyte=analyte,
        baseline_tae=baseline_tae,
        reference_tae=reference_tae,
        difference=difference,
        top_influencing_factors=top_factors,
    )


# =============================================================================
# Table Formatting and Export (R7.1 - R7.7)
# =============================================================================


def format_table_for_display(table: ComparisonTable) -> dict:
    """Format a ComparisonTable for structured display output.

    Produces a dictionary with formatted columns, data rows with superscript
    uncertainty indicators, and a numbered footnote section containing all
    Data_Source citations and Uncertainty_Notes.

    Per R7.1: columns are analyte, species, Curve_Model, Minimum_Slope, LoD,
    LoQ, Reportable_Range, TAE, CV_Percent, Data_Source.
    Per R7.2: footnote section lists all Data_Source citations.
    Per R7.3: superscript numeric indicators map to footnotes.
    Per R7.6: returns "no matching data" message for empty tables.

    Args:
        table: The ComparisonTable to format.

    Returns:
        Dictionary with keys:
        - "columns": list of column header strings
        - "rows": list of row dicts with formatted values
        - "footnotes": list of numbered footnote strings
        - "message": present only if table is empty (R7.6)
    """
    # R7.6: Handle empty results
    if not table.rows:
        return {"message": "No matching data found.", "columns": [], "rows": [], "footnotes": []}

    # Build numbered footnote list (R7.2)
    numbered_footnotes: list[str] = []
    footnote_index_map: dict[str, int] = {}  # footnote text -> 1-based index

    for footnote in table.footnotes:
        if footnote not in footnote_index_map:
            idx = len(numbered_footnotes) + 1
            footnote_index_map[footnote] = idx
            numbered_footnotes.append(f"[{idx}] {footnote}")

    # Column headers (R7.1)
    display_columns = [
        "Analyte",
        "Species",
        "Curve_Model",
        "Minimum_Slope",
        "LoD",
        "LoQ",
        "Reportable_Range",
        "TAE",
        "CV_Percent",
        "Data_Source",
    ]

    # Build formatted rows
    formatted_rows: list[dict] = []

    for analyte_name, model_rows in table.rows.items():
        for model_name, row in model_rows.items():
            # Format reportable range
            if row.reportable_range is not None:
                rr_display = f"{row.reportable_range[0]}-{row.reportable_range[1]}"
            else:
                rr_display = ""

            # Build uncertainty superscript indicators (R7.3)
            uncertainty_indicators: list[int] = []
            for note in row.uncertainty_notes:
                # Find the matching footnote
                for fn_text, fn_idx in footnote_index_map.items():
                    if note in fn_text:
                        uncertainty_indicators.append(fn_idx)
                        break

            # Format data source with citation reference
            data_source_display = row.data_source
            source_footnote_key = f"{model_name}: {row.data_source} data"
            if source_footnote_key in footnote_index_map:
                data_source_display = f"{row.data_source} [{footnote_index_map[source_footnote_key]}]"

            formatted_row = {
                "Analyte": row.analyte,
                "Species": row.species,
                "Curve_Model": row.curve_model or "",
                "Minimum_Slope": row.minimum_slope if row.minimum_slope is not None else "",
                "LoD": row.lod if row.lod is not None else "",
                "LoQ": row.loq if row.loq is not None else "",
                "Reportable_Range": rr_display,
                "TAE": row.tae_percent if row.tae_percent is not None else "",
                "CV_Percent": row.cv_percent if row.cv_percent is not None else "",
                "Data_Source": data_source_display,
                "Model": model_name,
                "Uncertainty_Indicators": uncertainty_indicators,
            }
            formatted_rows.append(formatted_row)

    return {
        "columns": display_columns,
        "rows": formatted_rows,
        "footnotes": numbered_footnotes,
    }


def export_table(
    table: ComparisonTable,
    options: ExportOptions,
    computation_params: dict | None = None,
) -> bytes | dict:
    """Export a ComparisonTable in the specified format.

    Per R7.4: supports CSV and PDF export formats.
    Per R7.5: includes citations, uncertainty notes, and computation params.
    Per R7.6: returns message for empty tables instead of export.
    Per R7.7: returns error dict on failure, retaining current state.

    Args:
        table: The ComparisonTable to export.
        options: ExportOptions controlling format and content inclusion.
        computation_params: Optional dict with computation parameters
            (e.g., Optical_Resolution, Curve_Model used).

    Returns:
        bytes: The exported file content (CSV or PDF) on success.
        dict: An error dict with "error" and "reason" keys on failure,
              or a message dict if the table is empty.
    """
    # R7.6: Handle empty table
    if not table.rows:
        return {"message": "No matching data found. Nothing to export."}

    try:
        if options.format == "csv":
            return _export_csv(table, options, computation_params)
        elif options.format == "pdf":
            return _export_pdf(table, options, computation_params)
        else:
            return {"error": "Export failed", "reason": f"Unsupported format: {options.format}"}
    except Exception as e:
        # R7.7: return error with reason, retain current state
        return {"error": "Export failed", "reason": str(e)}


def _export_csv(
    table: ComparisonTable,
    options: ExportOptions,
    computation_params: dict | None = None,
) -> bytes:
    """Export ComparisonTable as CSV bytes.

    CSV structure:
    - Section 1: header row + data rows
    - Section 2 (if include_citations): blank separator + footnotes
    - Section 3 (if include_computation_params): blank separator + params

    Args:
        table: The ComparisonTable to export.
        options: Export options.
        computation_params: Optional computation parameters.

    Returns:
        CSV file content as bytes.
    """
    output = io.StringIO()
    writer = csv.writer(output)

    # Header row
    headers = [
        "Analyte",
        "Species",
        "Curve_Model",
        "Minimum_Slope",
        "LoD",
        "LoQ",
        "Reportable_Range_Low",
        "Reportable_Range_High",
        "TAE_Percent",
        "CV_Percent",
        "Data_Source",
        "Model",
    ]

    if options.include_uncertainty_notes:
        headers.append("Uncertainty_Notes")

    writer.writerow(headers)

    # Data rows
    for analyte_name, model_rows in table.rows.items():
        for model_name, row in model_rows.items():
            csv_row = [
                row.analyte,
                row.species,
                row.curve_model or "",
                row.minimum_slope if row.minimum_slope is not None else "",
                row.lod if row.lod is not None else "",
                row.loq if row.loq is not None else "",
                row.reportable_range[0] if row.reportable_range else "",
                row.reportable_range[1] if row.reportable_range else "",
                row.tae_percent if row.tae_percent is not None else "",
                row.cv_percent if row.cv_percent is not None else "",
                row.data_source,
                model_name,
            ]

            if options.include_uncertainty_notes:
                csv_row.append("; ".join(row.uncertainty_notes) if row.uncertainty_notes else "")

            writer.writerow(csv_row)

    # Footnotes section (R7.5: include citations)
    if options.include_citations and table.footnotes:
        writer.writerow([])  # Blank separator
        writer.writerow(["# Citations / Footnotes"])
        for i, footnote in enumerate(table.footnotes, start=1):
            writer.writerow([f"[{i}]", footnote])

    # Computation parameters section (R7.5)
    if options.include_computation_params and computation_params:
        writer.writerow([])  # Blank separator
        writer.writerow(["# Computation Parameters"])
        for key, value in computation_params.items():
            writer.writerow([key, str(value)])

    return output.getvalue().encode("utf-8")


def _export_pdf(
    table: ComparisonTable,
    options: ExportOptions,
    computation_params: dict | None = None,
) -> bytes:
    """Export ComparisonTable as PDF bytes using ReportLab.

    PDF structure:
    - Title
    - Data table with styled headers
    - Footnotes section (if include_citations)
    - Computation parameters (if include_computation_params)
    - A4 page size

    Args:
        table: The ComparisonTable to export.
        options: Export options.
        computation_params: Optional computation parameters.

    Returns:
        PDF file content as bytes.
    """
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table as RLTable, TableStyle

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=15 * mm,
        leftMargin=15 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
    )

    styles = getSampleStyleSheet()
    elements: list = []

    # Title
    title_style = ParagraphStyle(
        "Title",
        parent=styles["Heading1"],
        fontSize=14,
        spaceAfter=12,
    )
    elements.append(Paragraph("Comparison Table Export", title_style))
    elements.append(Spacer(1, 6 * mm))

    # Build table data
    headers = [
        "Analyte",
        "Species",
        "Curve_Model",
        "Min_Slope",
        "LoD",
        "LoQ",
        "Range_Low",
        "Range_High",
        "TAE%",
        "CV%",
        "Source",
        "Model",
    ]
    table_data = [headers]

    for analyte_name, model_rows in table.rows.items():
        for model_name, row in model_rows.items():
            pdf_row = [
                row.analyte,
                row.species,
                row.curve_model or "",
                str(row.minimum_slope) if row.minimum_slope is not None else "",
                str(row.lod) if row.lod is not None else "",
                str(row.loq) if row.loq is not None else "",
                str(row.reportable_range[0]) if row.reportable_range else "",
                str(row.reportable_range[1]) if row.reportable_range else "",
                str(row.tae_percent) if row.tae_percent is not None else "",
                str(row.cv_percent) if row.cv_percent is not None else "",
                row.data_source,
                model_name,
            ]
            table_data.append(pdf_row)

    # Create ReportLab Table
    col_widths = [35 * mm, 25 * mm, 25 * mm, 20 * mm, 18 * mm, 18 * mm,
                  20 * mm, 20 * mm, 18 * mm, 18 * mm, 25 * mm, 35 * mm]

    # Adjust col_widths if wider than available page width
    page_width = A4[0] - 30 * mm  # Account for margins
    total_width = sum(col_widths)
    if total_width > page_width:
        scale = page_width / total_width
        col_widths = [w * scale for w in col_widths]

    rl_table = RLTable(table_data, colWidths=col_widths, repeatRows=1)
    rl_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.Color(0.2, 0.4, 0.6)),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 7),
        ("FONTSIZE", (0, 1), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 6),
        ("TOPPADDING", (0, 1), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 1), (-1, -1), 3),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.Color(0.95, 0.95, 0.95)]),
    ]))
    elements.append(rl_table)

    # Footnotes section (R7.5: include citations)
    if options.include_citations and table.footnotes:
        elements.append(Spacer(1, 8 * mm))
        footnote_title_style = ParagraphStyle(
            "FootnoteTitle",
            parent=styles["Heading3"],
            fontSize=10,
            spaceAfter=4,
        )
        elements.append(Paragraph("Citations / Footnotes", footnote_title_style))

        footnote_style = ParagraphStyle(
            "Footnote",
            parent=styles["Normal"],
            fontSize=7,
            leading=10,
        )
        for i, footnote in enumerate(table.footnotes, start=1):
            elements.append(Paragraph(f"[{i}] {footnote}", footnote_style))

    # Uncertainty notes section
    if options.include_uncertainty_notes:
        uncertainty_notes_found = False
        for analyte_name, model_rows in table.rows.items():
            for model_name, row in model_rows.items():
                if row.uncertainty_notes:
                    if not uncertainty_notes_found:
                        elements.append(Spacer(1, 6 * mm))
                        elements.append(Paragraph("Uncertainty Notes", ParagraphStyle(
                            "UncertaintyTitle",
                            parent=styles["Heading3"],
                            fontSize=10,
                            spaceAfter=4,
                        )))
                        uncertainty_notes_found = True
                    note_style = ParagraphStyle(
                        "UncertaintyNote",
                        parent=styles["Normal"],
                        fontSize=7,
                        leading=10,
                    )
                    for note in row.uncertainty_notes:
                        elements.append(Paragraph(
                            f"{model_name} ({analyte_name}): {note}", note_style
                        ))

    # Computation parameters section (R7.5)
    if options.include_computation_params and computation_params:
        elements.append(Spacer(1, 6 * mm))
        param_title_style = ParagraphStyle(
            "ParamTitle",
            parent=styles["Heading3"],
            fontSize=10,
            spaceAfter=4,
        )
        elements.append(Paragraph("Computation Parameters", param_title_style))

        param_style = ParagraphStyle(
            "Param",
            parent=styles["Normal"],
            fontSize=7,
            leading=10,
        )
        for key, value in computation_params.items():
            elements.append(Paragraph(f"{key}: {value}", param_style))

    # Build PDF
    doc.build(elements)
    return buffer.getvalue()
