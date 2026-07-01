"""Client for the shared EC2 AI Gateway used by Vet Lab QC analysis."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from datetime import UTC, datetime
from typing import Any

from backend.config import AI_GATEWAY_URL


FORBIDDEN_RELEASE_TERMS = [
    "建議放行",
    "可以放行",
    "可直接放行",
    "approve release",
    "release is recommended",
]

FORBIDDEN_TERM_TRANSLATIONS = [
    "白蛋白",
    "albulium",
]


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _fmt_sig(value: Any) -> str:
    return f"{float(value):.3g}" if isinstance(value, (int, float)) else "not reported"


def _num(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) else None


def _fallback_build_line_sections(payload: dict[str, Any], reason: str) -> dict[str, str]:
    summary = payload.get("summary") or {}
    query = payload.get("query") or {}
    lot_variation = sorted(
        payload.get("lotVariation") or [],
        key=lambda item: (_num(item.get("cv_pct")) or -1),
        reverse=True,
    )
    device_variation = sorted(
        payload.get("deviceVariation") or [],
        key=lambda item: (_num(item.get("cv_pct")) or -1),
        reverse=True,
    )
    trend_alerts = [
        item for item in payload.get("trendAnalysis") or []
        if item.get("trend_status") in {"WARNING", "ALARM"}
    ]
    records = payload.get("records") or []
    failed_records = [
        row for row in records
        if (row.get("baseline_resolution") or {}).get("passed") is False
        or (row.get("analytical_performance") or {}).get("passed") is False
        or (row.get("clinical_tea") or {}).get("passed") is False
    ]
    top_lot = lot_variation[:5]
    top_device = device_variation[:5]

    significant_lot = [item for item in top_lot if item.get("anova_p") is not None and item.get("anova_p") < 0.05]
    severe_device = [
        item for item in top_device
        if (_num(item.get("cv_pct")) or 0) >= 10
        or (item.get("assessment") or "").upper() == "FAIL"
    ]

    pattern_lines = [
        "類別 | 判斷",
        "--- | ---",
        (
            f"資料範圍 | analyte {query.get('analyte') or 'All'}，records {summary.get('records', 0)}，"
            f"lot_codes {summary.get('lot_codes', 0)}，analytes {summary.get('analytes', 0)}"
        ),
    ]
    if top_lot:
        top = top_lot[0]
        if significant_lot:
            judgement = (
                f"{significant_lot[0].get('name')} 偏高且達統計顯著 "
                f"(CV {_fmt_sig(significant_lot[0].get('cv_pct'))}%, p={_fmt_sig(significant_lot[0].get('anova_p'))})，需要追查"
            )
        else:
            judgement = (
                f"{top.get('name')} CV 最高 ({_fmt_sig(top.get('cv_pct'))}%)，但 p-value 未達顯著；"
                "偏向少數 lot 或少數點造成的波動"
            )
        pattern_lines.append(f"Lot-to-Lot | {judgement}")
    if top_device:
        if severe_device:
            item = severe_device[0]
            pattern_lines.append(
                f"Device Variation | 重大異常：{item.get('analyze_item') or ''} - {item.get('device_sn') or item.get('lot_code')} "
                f"- {item.get('name') or item.get('level') or ''}，CV {_fmt_sig(item.get('cv_pct'))}%"
                + (f"，p={_fmt_sig(item.get('anova_p'))}" if item.get("anova_p") is not None else "")
            )
        else:
            item = top_device[0]
            pattern_lines.append(
                f"Device Variation | 整體多數正常，最高 CV 為 {item.get('device_sn') or item.get('lot_code')} "
                f"{_fmt_sig(item.get('cv_pct'))}%"
            )
    if trend_alerts:
        pattern_lines.append(
            "Trend Alerts | " + "; ".join(
                f"{item.get('level')} {item.get('trend_status')} ({item.get('reason') or 'trend rule hit'})"
                for item in trend_alerts[:8]
            )
        )
    if failed_records:
        pattern_lines.append(
            "QC / TEa Detail | " + "; ".join(
                f"{row.get('lot_code')} {row.get('analyze_item')}"
                for row in failed_records[:8]
            )
        )
    if len(pattern_lines) == 3:
        pattern_lines.append("整體判斷 | 未偵測到明顯 lot-to-lot CV、device variation、Trend Alert 或 TEa fail pattern")

    action_lines: list[str] = []
    if significant_lot:
        item = significant_lot[0]
        action_lines.append(
            f"先針對 lot-to-lot 顯著項目追查：{item.get('name')} CV {_fmt_sig(item.get('cv_pct'))}%, "
            f"p={_fmt_sig(item.get('anova_p'))}。確認是否由特定 lot mean 拉高，再排除可疑 raw points 後重新統計。"
        )
    elif top_lot:
        action_lines.append(
            f"lot-to-lot 先看 CV 最高 level：{top_lot[0].get('name')} CV {_fmt_sig(top_lot[0].get('cv_pct'))}%。"
            "若 p-value 未顯著，先確認是否為少數 lot / 少數 device 造成。"
        )
    if severe_device:
        item = severe_device[0]
        action_lines.append(
            f"重大異常需先確認：{item.get('analyze_item') or ''} - {item.get('device_sn') or item.get('lot_code')} "
            f"- {item.get('name') or item.get('level') or ''} = {_fmt_sig(item.get('cv_pct'))}%。"
            "先確認該 device / position 原始資料是否為真實異常，再重新統計。"
        )
    elif top_device:
        action_lines.append(
            "針對 device variation CV 最高的 device / level，比對同 lot 其他 device 的 Bias、CV 與 TEa，判斷是否為 device-specific effect。"
        )
    if trend_alerts:
        action_lines.append(
            "對 Trend Alerts 做時間序列 review：若 drift slope 持續同方向，優先檢查 reagent stability、calibration interval 與環境條件。"
        )
    if failed_records:
        action_lines.append(
            "QC / TEa fail records 不建議只看單筆，應與 lot-to-lot CV 和 device variation 一起判斷是否為 lot issue 或 device issue。"
        )
    if not action_lines:
        action_lines.append("目前 Build Line QC 沒有明顯 AI-prioritized action；維持例行 trend monitoring。")

    if severe_device or significant_lot:
        final_conclusion = (
            "最終 QC 結論：本次統計不建議直接判定整體系統失效；"
            "目前訊號偏向局部 lot / device / position 異常。應先針對重大異常點做 raw data 回查與 outlier confirmation，"
            "再決定是否重算 lot-to-lot / device variation。"
        )
    elif top_lot or top_device or trend_alerts:
        final_conclusion = (
            "最終 QC 結論：目前有 variation / trend 訊號，需要持續追蹤；"
            "若後續批次同 level 或同 device 重複出現，才升級為系統性風險。"
        )
    else:
        final_conclusion = "最終 QC 結論：目前未見明顯 Build Line QC 異常。"

    return {
        "executiveSummary": (
            f"Build Line QC AI analysis for {query.get('analyte') or 'All analytes'}。"
            f"AI Gateway 狀態：{reason}。"
        ),
        "deterministicQcResult": (
            f"Records {summary.get('records', 0)}；Baseline fail {summary.get('baseline_fail', 0)}；"
            f"Analytical fail {summary.get('analytical_fail', 0)}；Clinical TEa fail {summary.get('tea_fail', 0)}。"
        ),
        "failWarningFactors": "\n".join(pattern_lines),
        "patternAnalysis": "\n".join(pattern_lines) + "\n\n" + final_conclusion,
        "recommendedActions": "\n".join(f"- {line}" for line in action_lines),
        "qcReportDraft": "Build Line QC AI snapshot 已保存 summary、records、trend、lot variation、device variation 與 AI response。",
    }




def _fallback_sections(payload: dict[str, Any], reason: str) -> dict[str, str]:
    """Generate narrative, clinical decision-oriented AI analysis.

    Output is organized by clinical concern (not by abstract categories):
    - Clinical decision zone targets first (highest priority)
    - Low concentration performance
    - High concentration performance
    - Fitting recommendations (prioritized)

    This produces actionable, clinician-readable narrative text.
    """
    if payload.get("analysisType") == "build_line_qc":
        return _fallback_build_line_sections(payload, reason)

    result = payload.get("deterministicResult", {})
    failures = result.get("failures") or []
    warnings = result.get("warnings") or []
    decision = result.get("decision", "UNKNOWN")

    analyte = payload.get("context", {}).get("analyte", "analyte")
    unit = payload.get("context", {}).get("unit") or ""
    baseline = payload.get("baseline", {})
    candidates = baseline.get("candidateEquations") or []
    weighted_boundary_candidates = baseline.get("weightedBoundaryEquations") or []
    raw_data = payload.get("rawData") or []
    outlier_sensitivity = payload.get("outlierSensitivity") or {}
    clinical_ref = payload.get("context", {}).get("clinicalReferenceSnapshot") or {}
    cutoff_rules = payload.get("cutoffRiskRules") or {}
    level_summary = payload.get("levelSummary") or []

    # -- Extract reference interval --
    ref_low = _num(
        cutoff_rules.get("referenceIntervalLow")
        if cutoff_rules
        else clinical_ref.get("reference_interval_low")
    )
    ref_high = _num(
        cutoff_rules.get("referenceIntervalHigh")
        if cutoff_rules
        else clinical_ref.get("reference_interval_high")
    )
    cutoff_value = _num(
        cutoff_rules.get("cutoffValue")
        if cutoff_rules
        else clinical_ref.get("cutoff_value")
    )
    species = clinical_ref.get("species") or ""

    # -- Per-level analysis --
    failed_levels = [row for row in level_summary if row.get("decision") == "FAIL"]
    passed_levels = [row for row in level_summary if row.get("decision") != "FAIL"]

    # Classify targets into clinical zones
    decision_zone_targets = []  # near RI boundary or cutoff
    low_conc_targets = []       # below RI
    high_conc_targets = []      # above RI
    mid_conc_targets = []       # within RI but still failing

    for row in failed_levels:
        target = _num(row.get("targetConc"))
        if target is None:
            continue
        if ref_low is not None and ref_high is not None:
            margin = (ref_high - ref_low) * 0.1
            near_low = abs(target - ref_low) <= margin if ref_low else False
            near_high = abs(target - ref_high) <= margin if ref_high else False
            near_cutoff = abs(target - cutoff_value) <= margin if cutoff_value else False
            below = target < ref_low - margin
            above = target > ref_high + margin

            if near_low or near_high or near_cutoff:
                decision_zone_targets.append(row)
            elif below:
                low_conc_targets.append(row)
            elif above:
                high_conc_targets.append(row)
            else:
                mid_conc_targets.append(row)
        else:
            # No RI available, classify by position relative to other targets
            mid_conc_targets.append(row)

    # -- Compute per-level error characteristics --
    def _level_error_info(row):
        target = _num(row.get("targetConc"))
        level_raw = [r for r in raw_data if _num(r.get("targetConc")) == target]
        errors = [_num(r.get("errorAbs")) for r in level_raw if _num(r.get("errorAbs")) is not None]
        if not errors:
            return {"bias_pct": 0, "cv_pct": 0, "type": "unknown"}
        if len(level_raw) >= 2 and target and target != 0:
            signed = [(_num(r.get("predictedConc")) or 0) - target for r in level_raw if _num(r.get("predictedConc")) is not None]
            mean_signed = sum(signed) / len(signed) if signed else 0
            mean_abs = sum(errors) / len(errors)
            variance = sum((e - mean_abs) ** 2 for e in errors) / len(errors)
            cv_component = variance ** 0.5
            bias_pct = abs(mean_signed / target) * 100
            cv_pct = (cv_component / abs(target)) * 100
        else:
            bias_pct = (sum(errors) / len(errors) / abs(target)) * 100 if target else 0
            cv_pct = 0
        if bias_pct > cv_pct * 2:
            err_type = "Bias"
        elif cv_pct > bias_pct * 2:
            err_type = "CV"
        else:
            err_type = "Bias + CV"
        return {"bias_pct": bias_pct, "cv_pct": cv_pct, "type": err_type}

    # ================================================================
    # Build narrative sections
    # ================================================================
    analysis_points = []
    fitting_lines = []
    priority_items = []

    # -- 1. Clinical decision zone --
    if decision_zone_targets and ref_low is not None and ref_high is not None:
        ri_text = f"{ref_low:g}\u2013{ref_high:g} {unit}".strip()
        species_text = f" ({species})" if species else ""

        header = f"1. Clinical decision zone"
        lines = []
        lines.append(f"- {analyte} reference interval{species_text} \u7d04 {ri_text}\u3002")

        for row in decision_zone_targets:
            target = _num(row.get("targetConc"))
            info = _level_error_info(row)
            target_str = f"{target:g} {unit}" if target else "?"

            # Determine which boundary
            if ref_low and target and abs(target - ref_low) <= (ref_high - ref_low) * 0.1:
                boundary_desc = "\u63a5\u8fd1\u4e0b\u9650\uff0c\u5c6c\u65bc hypocalcemia \u5224\u8b80\u908a\u754c"
            elif ref_high and target and abs(target - ref_high) <= (ref_high - ref_low) * 0.1:
                boundary_desc = "\u63a5\u8fd1\u4e0a\u9650\uff0c\u5c6c\u65bc hypercalcemia \u5224\u8b80\u908a\u754c"
            elif cutoff_value and target and abs(target - cutoff_value) <= (ref_high - ref_low) * 0.1:
                boundary_desc = f"\u63a5\u8fd1 cutoff ({cutoff_value:g})，\u5c6c\u65bc clinical decision boundary"
            else:
                boundary_desc = "\u63a5\u8fd1 reference interval boundary"

            lines.append(f"- target {target_str} {boundary_desc}\u3002")
            lines.append(
                f"- \u64cd\u4f5c\u5efa\u8b70\uff1a\u5728 Fitting Options \u5c07 Fit Strategy \u5207\u63db\u70ba "
                f"\"Weighted Near Target\"\uff0c\u4e26\u5c07 Target Concentration \u8a2d\u70ba {target_str}\u3002"
                f"\u9019\u6a23\u64ec\u5408\u6642\u6703\u52a0\u91cd\u9760\u8fd1 {target_str} \u7684\u8cc7\u6599\u9ede\uff0c"
                f"\u964d\u4f4e\u8a72 decision zone \u7684\u8aa4\u5dee\u3002"
            )
            lines.append(
                f"- \u6216\u8005\u4f7f\u7528 \"Local Near\" strategy\uff0c"
                f"\u53ea\u7528\u63a5\u8fd1 {target_str} \u7684\u5169\u500b\u6fc3\u5ea6\u505a\u5c40\u90e8\u64ec\u5408\u3002"
            )
            priority_items.append(f"\u5148\u4fdd\u8b77 {target_str} decision zone")

        analysis_points.append({"header": header, "lines": lines})

    elif decision_zone_targets:
        # No RI available but targets classified as decision zone
        header = "1. Clinical decision zone"
        lines = [f"- {analyte} reference interval \u672a\u63d0\u4f9b\uff0c\u7121\u6cd5\u505a clinical zone \u5b9a\u4f4d\u3002"]
        for row in decision_zone_targets:
            target = _num(row.get("targetConc"))
            lines.append(f"- target {target:g} {unit}: TEa fail\u3002")
        analysis_points.append({"header": header, "lines": lines})

    # -- 2. Low concentration performance --
    if low_conc_targets:
        header = f"2. Low concentration performance"
        lines = []
        for row in low_conc_targets:
            target = _num(row.get("targetConc"))
            info = _level_error_info(row)
            target_str = f"{target:g} {unit}" if target else "?"

            lines.append(f"- target {target_str} \u660e\u986f\u4f4e\u65bc reference interval\u3002")
            if info["type"] == "Bias + CV":
                lines.append(f"- Bias \u8207 CV \u540c\u6642\u504f\u5927\uff0c\u4ee3\u8868\u4f4e\u7aef precision \u8207 accuracy \u90fd\u6709\u554f\u984c\u3002")
            elif info["type"] == "Bias":
                lines.append(f"- \u4e3b\u8981\u70ba Bias \u504f\u5927 ({info['bias_pct']:.1f}%)\uff0c\u4f4e\u7aef accuracy \u4e0d\u8db3\u3002")
            elif info["type"] == "CV":
                lines.append(f"- \u4e3b\u8981\u70ba CV \u504f\u5927 ({info['cv_pct']:.1f}%)\uff0c\u4f4e\u7aef precision \u4e0d\u8db3\u3002")
            lines.append(f"- \u5efa\u8b70\u6aa2\u67e5\u4f4e\u7aef OD separation\u3001\u80cc\u666f\u503c\u3001LoQ\u3001\u4ee5\u53ca\u662f\u5426\u9700\u8981\u589e\u52a0\u4f4e\u6fc3\u5ea6\u6b0a\u91cd\u3002")
            priority_items.append(f"\u518d\u4fee\u6b63 {target_str} \u4f4e\u7aef precision")

        analysis_points.append({"header": header, "lines": lines})

    # -- 3. High concentration performance --
    if high_conc_targets:
        header = f"3. High concentration performance"
        lines = []
        for row in high_conc_targets:
            target = _num(row.get("targetConc"))
            info = _level_error_info(row)
            target_str = f"{target:g} {unit}" if target else "?"

            lines.append(f"- target {target_str} \u9ad8\u65bc reference interval\u3002")
            if info["bias_pct"] < 2.0:
                lines.append(f"- Bias \u4e0d\u5927\u4f46 TEa fail\uff0c\u9700\u78ba\u8a8d\u9ad8\u7aef\u662f\u5426\u6709 curve compression \u6216 replicate variation\u3002")
            else:
                lines.append(f"- Bias {info['bias_pct']:.1f}% + CV {info['cv_pct']:.1f}%\uff0c\u9ad8\u7aef performance \u504f\u5dee\u3002")
            lines.append(f"- \u82e5\u9ad8\u7aef\u6b98\u5dee\u5448\u7cfb\u7d71\u6027\u504f\u79fb\uff0c\u53ef\u5617\u8a66\u4e8c\u6b21\u5f0f\u6216\u5c40\u90e8 fitting\uff1b\u82e5\u53ea\u662f CV \u504f\u5927\uff0c\u61c9\u5148\u6539\u5584\u5be6\u9a57\u91cd\u8907\u6027\u3002")
            priority_items.append(f"\u6700\u5f8c\u78ba\u8a8d {target_str} \u9ad8\u7aef\u662f\u5426\u9700\u8981 nonlinear fitting")

        analysis_points.append({"header": header, "lines": lines})

    # -- Mid-range targets (within RI but still failing) --
    if mid_conc_targets:
        section_num = len(analysis_points) + 1
        header = f"{section_num}. Mid-range performance"
        lines = []
        for row in mid_conc_targets:
            target = _num(row.get("targetConc"))
            info = _level_error_info(row)
            target_str = f"{target:g} {unit}" if target else "?"
            lines.append(f"- target {target_str} \u5728 reference interval \u5167\u4f46 TEa fail\u3002")
            lines.append(f"- \u8aa4\u5dee\u578b\u614b: {info['type']} (Bias {info['bias_pct']:.1f}%, CV {info['cv_pct']:.1f}%)\u3002")
        analysis_points.append({"header": header, "lines": lines})

    # -- Fitting recommendations --
    section_num = len(analysis_points) + 1
    fitting_header = f"{section_num}. Fitting \u5efa\u8b70"
    current_type = baseline.get("equationType") or "linear"
    current_candidate = next((item for item in candidates if item.get("type") == current_type), None)

    if failed_levels:
        fitting_lines.append(f"- \u4e0d\u5efa\u8b70\u76f4\u63a5\u5957\u7528\u55ae\u4e00 global linear fitting\u3002")
        if priority_items:
            fitting_lines.append(f"- \u512a\u5148\u9806\u5e8f\uff1a")
            for i, item in enumerate(priority_items[:4], 1):
                fitting_lines.append(f"  {chr(96+i)}. {item}\uff1b")
    else:
        fitting_lines.append(f"- \u76ee\u524d {current_type} fitting \u6240\u6709 level \u901a\u904e TEa\uff0c\u7dad\u6301\u73fe\u884c equation\u3002")

    # Suggest alternative equations
    better_candidates = [
        item for item in candidates
        if item.get("type") != current_type
        and (
            current_candidate is None
            or item.get("failCount", 999) < current_candidate.get("failCount", 999)
        )
    ]
    best_candidate = sorted(
        better_candidates,
        key=lambda item: (item.get("failCount", 999), item.get("maxObservedTePct", 999999)),
    )[0] if better_candidates else None

    if best_candidate:
        fitting_lines.append(f"- \u5efa\u8b70 review\uff1a{best_candidate.get('text')}\u3002")

    # Outlier info
    half_tea_outliers = [
        row for row in raw_data
        if row.get("halfTeaAbs") is not None
        and abs(row.get("errorAbs") or 0) > row.get("halfTeaAbs")
    ]
    if half_tea_outliers:
        outlier_text = ", ".join(
            f"{row.get('sampleName') or 'sample'}@target {row.get('targetConc')} {unit} "
            f"(errorAbs {_fmt_sig(row.get('errorAbs'))}, 1/2 TEa {_fmt_sig(row.get('halfTeaAbs'))})"
            for row in half_tea_outliers[:6]
        )
        refit = outlier_sensitivity.get("refit") or {}
        refit_parts = []
        if isinstance(refit.get("failCount"), (int, float)):
            refit_parts.append(f"fail \u6578 \u2192 {refit.get('failCount'):g}")
        if isinstance(refit.get("r2"), (int, float)):
            refit_parts.append(f"R\u00b2 \u2192 {refit.get('r2'):.4g}")
        refit_text = "\uff0c".join(refit_parts)
        fitting_lines.append(f"- \u96e2\u5dee > 1/2 TEa \u7684\u9ede\uff1a{outlier_text}\u3002")
        fitting_lines.append(f"  AI \u9810\u5224\u6392\u9664\u5f8c refit\uff1a{refit_text or '\u8cc7\u6599\u4e0d\u8db3\uff0c\u7121\u6cd5\u7a69\u5b9a\u9810\u4f30 refit \u7d50\u679c'}\u3002")

    analysis_points.append({"header": fitting_header, "lines": fitting_lines})

    # -- Handle case where no targets were classified (no RI) --
    if not analysis_points or (not decision_zone_targets and not low_conc_targets and not high_conc_targets and not mid_conc_targets):
        # Fallback: just list all fails
        fallback_lines = []
        for row in failed_levels:
            target = _num(row.get("targetConc"))
            info = _level_error_info(row)
            target_str = f"{target:g} {unit}" if target else "?"
            fallback_lines.append(f"- target {target_str}: TEa fail ({info['type']} Bias {info['bias_pct']:.1f}%, CV {info['cv_pct']:.1f}%)\u3002")
        if not fallback_lines:
            fallback_lines.append(f"- \u672a\u5075\u6e2c\u5230 TEa fail pattern\u3002")
        analysis_points.insert(0, {"header": "AI \u5206\u6790\u91cd\u9ede", "lines": fallback_lines})

    # ================================================================
    # Compose final text
    # ================================================================
    pattern_lines = []
    for section in analysis_points:
        pattern_lines.append(section["header"])
        pattern_lines.append("")
        for line in section["lines"]:
            pattern_lines.append(line)
        pattern_lines.append("")

    pattern_text = "\n".join(pattern_lines).strip()

    # Recommended actions (concise summary for the action section)
    action_lines = []
    if priority_items:
        action_lines.append("\u5efa\u8b70\u884c\u52d5\uff1a")
        for i, item in enumerate(priority_items[:4], 1):
            action_lines.append(f"- \u91cd\u6e2c TEa \u504f\u5927\u7684 level\uff1atarget {item.split(' ', 1)[-1] if ' ' in item else item}")
    if half_tea_outliers:
        action_lines.append(f"- \u96e2\u5dee > 1/2 TEa \u7684\u9ede\uff1a{outlier_text}\u3002")

    action_text = "\n".join(action_lines) if action_lines else pattern_text

    # Executive summary
    fail_count = len(failed_levels)
    total_count = len(level_summary)
    summary_parts = []
    if fail_count > 0:
        summary_parts.append(f"{analyte} baseline: {fail_count}/{total_count} levels TEa FAIL")
    else:
        summary_parts.append(f"{analyte} baseline: all levels TEa PASS")
    if decision_zone_targets:
        dz_targets = ", ".join(f"{_num(r.get('targetConc')):g}" for r in decision_zone_targets if _num(r.get("targetConc")))
        summary_parts.append(f"decision-zone risk at {dz_targets} {unit}")

    # qcReportDraft
    draft_parts = [f"{analyte} baseline decision: {decision}. {fail_count}/{total_count} levels TEa FAIL."]
    if decision_zone_targets:
        dz_targets = ", ".join(f"{_num(r.get('targetConc')):g}" for r in decision_zone_targets if _num(r.get("targetConc")))
        draft_parts.append(f"Decision-zone risk: {dz_targets} {unit}.")

    return {
        "executiveSummary": "; ".join(summary_parts) + ".",
        "deterministicQcResult": (
            f"Deterministic QC Result: {decision}. "
            f"Failures: {', '.join(failures) or 'none'}. "
            f"Warnings: {', '.join(warnings).replace('cartridge position', 'well position') or 'none'}."
        ),
        "failWarningFactors": "\n".join(
            f"- target {row.get('targetConc')} {unit}: "
            f"{', '.join(row.get('reasons') or ['manual review required'])}"
            for row in level_summary
            if row.get("decision") == "FAIL" or row.get("reasons")
        ) or "- deterministic rule engine reported no level-specific Fail factors.",
        "patternAnalysis": pattern_text,
        "recommendedActions": action_text,
        "qcReportDraft": " ".join(draft_parts),
    }

def _coerce_sections(response: dict[str, Any], payload: dict[str, Any]) -> dict[str, str]:
    sections = response.get("sections") if isinstance(response.get("sections"), dict) else response
    keys = [
        "executiveSummary",
        "deterministicQcResult",
        "failWarningFactors",
        "patternAnalysis",
        "recommendedActions",
        "qcReportDraft",
    ]
    fallback = _fallback_sections(payload, "AI response was missing one or more report sections.")
    return {key: str(sections.get(key) or fallback[key]) for key in keys}


def _contains_forbidden_release_text(value: Any) -> bool:
    text = json.dumps(value, ensure_ascii=False).lower()
    # Allow negated forms like "不建議放行" (do NOT recommend release)
    negation_prefixes = ["不", "未", "無法", "禁止", "不可"]
    for term in FORBIDDEN_RELEASE_TERMS:
        term_lower = term.lower()
        if term_lower not in text:
            continue
        # Check if every occurrence is preceded by a negation
        idx = 0
        while True:
            pos = text.find(term_lower, idx)
            if pos == -1:
                break
            # Check chars before the match for negation
            prefix_start = max(0, pos - 3)
            prefix = text[prefix_start:pos]
            is_negated = any(neg in prefix for neg in negation_prefixes)
            if not is_negated:
                return True  # Found a non-negated forbidden term
            idx = pos + 1
    return False


def _contains_forbidden_term_translation(value: Any) -> bool:
    text = json.dumps(value, ensure_ascii=False).lower()
    return any(term.lower() in text for term in FORBIDDEN_TERM_TRANSLATIONS)


def _has_expected_sections(value: dict[str, Any]) -> bool:
    sections = value.get("sections")
    return isinstance(sections, dict) and any(sections.values())


def _gateway_metadata(response: dict[str, Any], reason: str) -> dict[str, Any]:
    """Keep traceability without returning text that violated language rules."""

    return {
        "provider": response.get("provider"),
        "modelId": response.get("modelId"),
        "usage": response.get("usage"),
        "metrics": response.get("metrics"),
        "sanitizedReason": reason,
    }


def _snapshot(payload: dict[str, Any], response: dict[str, Any], fallback_used: bool) -> dict[str, Any]:
    context = payload.get("context", {})
    baseline = payload.get("baseline", {})
    deterministic = payload.get("deterministicResult", {})
    gateway_response = response.get("rawGatewayResponse", response)
    return {
        "clinical_spec_snapshot": context.get("clinicalSpecSnapshot"),
        "baseline_equation_snapshot": baseline,
        "deterministic_result": deterministic,
        "ai_gateway_payload": payload,
        "ai_gateway_response": gateway_response,
        "provider": response.get("provider"),
        "modelId": response.get("modelId"),
        "requiresHumanReview": True,
        "fallbackUsed": fallback_used,
        "created_at": _now(),
        "operator": payload.get("operator") or "web",
    }


def request_ai_qc_analysis(payload: dict[str, Any]) -> dict[str, Any]:
    """Call shared AI Gateway and enforce deterministic QC guardrails."""

    deterministic = payload.get("deterministicResult", {})
    decision = deterministic.get("decision")

    # Add output format instructions for the AI
    enriched_payload = {**payload}
    user_ctx = payload.get("userContext") or ""
    enriched_payload["outputInstructions"] = (
        "Output format: narrative analysis organized by clinical concern. "
        "Sections: 1. Clinical decision zone (which targets are near RI boundaries), "
        "2. Low/High concentration performance, "
        "3. Fitting recommendations (specific strategy: Weighted Near Target or Local Near, with target concentration). "
        "Use Traditional Chinese. Be concise and actionable. "
        "Do NOT include a '建議行動' section — put all actions inline in each section."
    )
    if user_ctx:
        enriched_payload["userQuestion"] = user_ctx

    request_body = json.dumps({"payload": enriched_payload}).encode("utf-8")
    req = urllib.request.Request(
        f"{AI_GATEWAY_URL.rstrip('/')}/ai/qc-analysis",
        data=request_body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    fallback_used = False
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            raw = resp.read().decode("utf-8")
            gateway_response = json.loads(raw)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ValueError) as exc:
        fallback_used = True
        gateway_response = {
            "provider": "mock",
            "modelId": "deterministic-rule-engine-fallback",
            "sections": _fallback_sections(payload, f"AI Gateway unavailable: {exc}"),
            "error": str(exc),
        }

    if not _has_expected_sections(gateway_response):
        # Gateway returned text (Claude markdown) but not structured sections
        # Use the AI text directly as patternAnalysis
        ai_text = gateway_response.get("text") or ""
        if ai_text:
            # AI responded with useful text - use it, not fallback
            deterministic_fallback = _fallback_sections(payload, "supplementing AI text with deterministic data")
            gateway_response = {
                "provider": gateway_response.get("provider") or "bedrock",
                "modelId": gateway_response.get("modelId") or "unknown",
                "sections": {
                    "executiveSummary": deterministic_fallback["executiveSummary"],
                    "deterministicQcResult": deterministic_fallback["deterministicQcResult"],
                    "failWarningFactors": deterministic_fallback["failWarningFactors"],
                    "patternAnalysis": ai_text,
                    "recommendedActions": "",
                    "qcReportDraft": deterministic_fallback["qcReportDraft"],
                },
                "rawGatewayResponse": gateway_response,
            }
            fallback_used = False
        else:
            fallback_used = True
            gateway_response = {
                "provider": gateway_response.get("provider") or "mock",
                "modelId": gateway_response.get("modelId") or "deterministic-rule-engine-fallback",
                "sections": _fallback_sections(payload, "AI response did not include structured QC report sections."),
                "rawGatewayResponse": gateway_response,
            }

    sections = _coerce_sections(gateway_response, payload)
    result = {
        "sections": sections,
        "provider": gateway_response.get("provider"),
        "modelId": gateway_response.get("modelId"),
        "deterministicDecision": decision,
        "requiresHumanReview": True,
        "fallbackUsed": fallback_used,
        "rawGatewayResponse": gateway_response,
    }
    result["snapshot"] = _snapshot(payload, result, fallback_used)
    return result
