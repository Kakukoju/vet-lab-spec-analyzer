# Requirements Document

## Introduction

本系統為獸醫光學檢測分析儀之規格設計與分析工具。核心目標是根據蒐集到的各物種（狗、貓、馬、禽鳥）檢測指標（如 ALB、BUN 等生化項目）數據，結合光學系統的解析度限制（如 0.01 OD），計算各項 analyte 的 baseline 規格設計參數，包含：最小斜率、最低/最高 OD 與對應檢測濃度、校正曲線模型（線性、二次多項式、對數 ln）之適用性分析，以及影響因子評估。

系統同時收錄主要廠商（IDEXX、Heska、Abaxis/Zoetis、Sysmex、Horiba 等）的分析儀規格數據作為參考基準，並整合獸醫病理學文獻補強物種特異性參考區間，最終協助設計人員決定光學分析儀的最小可容許誤差 baseline。

## Glossary

- **Analyzer**: 利用光學原理（吸光度/比色法/比濁法）檢測 analyte 濃度的獸醫實驗室分析儀器
- **OD (Optical Density)**: 光學密度，又稱吸光度（Absorbance），量測光通過樣本後衰減程度的單位
- **Optical_Resolution**: 光學解析度，分析儀光學系統可分辨的最小 OD 變化量（如 0.01 OD 或 0.001 OD）
- **Calibration_Curve**: 校正曲線，描述 OD 值與 analyte 濃度對應關係的數學模型
- **Curve_Model**: 曲線擬合模型類別，包含線性（Linear）、二次多項式（Quadratic）、對數（Logarithmic/ln）等
- **Slope**: 斜率，校正曲線中 OD 對濃度變化的靈敏度（ΔOD/ΔConcentration）
- **Minimum_Slope**: 最小斜率，在給定光學解析度下，能產生有意義量測區分的最低斜率值
- **TAE (Total Allowable Error)**: 總允許誤差，包含系統誤差與隨機誤差之總和
- **Cut-off_Value**: 截斷值，區分正常與異常結果的閾值濃度
- **LoD (Limit of Detection)**: 最低可偵測值，分析儀能可靠偵測待測物存在的最低濃度
- **LoQ (Limit of Quantification)**: 定量極限，分析儀能可靠定量的最低濃度
- **Reportable_Range**: 可報告範圍，分析儀能準確報告的濃度區間（最低至最高）
- **CV_Percent**: 變異係數百分比，精密度的標準化指標
- **Linearity**: 線性，量測值與實際值在特定範圍內呈線性關係的能力
- **Precision**: 精密度，重複量測同一檢體結果的一致性
- **Accuracy**: 準確度，量測值與真值的接近程度
- **Reference_Interval**: 參考區間，健康動物族群的正常值範圍
- **Species**: 物種，本系統涵蓋犬（Dog）、貓（Cat）、馬（Horse）、禽鳥（Avian）
- **Analyte**: 待測物，如 ALB（白蛋白）、BUN（血液尿素氮）、GLU（葡萄糖）、CREA（肌酐酸）等
- **Baseline_Spec**: 基線規格，根據光學解析度與 analyte 特性計算出的最低可接受檢測規格
- **Manufacturer**: 分析儀製造商
- **Data_Source**: 數據來源，廠商規格文件或同行評審文獻
- **Uncertainty_Note**: 不確定性標註
- **Spec_Catalog**: 規格目錄，儲存所有分析儀規格與 analyte 數據的集合
- **Baseline_Calculator**: 基線規格計算引擎，根據光學參數與 analyte 特性推算設計規格的核心模組
- **Comparison_Engine**: 比較引擎，執行跨機型、跨物種規格比對的系統模組
- **Influencing_Factor**: 影響因子，影響 OD-濃度關係的變因（如溫度、波長、光徑長度、試劑穩定性、基質效應等）

## Requirements

### Requirement 1: 光學 Baseline 規格計算

**User Story:** 作為分析儀設計工程師，我想要根據光學解析度自動計算各 analyte 的 baseline 規格參數，以便確定儀器設計的最低可接受性能。

#### Acceptance Criteria

1. WHEN the user inputs an Optical_Resolution value in the range of 0.001 to 0.1 OD, THE Baseline_Calculator SHALL compute the Minimum_Slope required for each analyte such that the resulting concentration increment (Optical_Resolution / Slope) is less than or equal to the analyte's clinically required discrimination threshold
2. WHEN the user inputs a valid Optical_Resolution value and Calibration_Curve parameters (slope and intercept) for an analyte, THE Baseline_Calculator SHALL compute the minimum OD value and its corresponding minimum detectable concentration (LoD) based on the Optical_Resolution and the analyte's Calibration_Curve parameters
3. WHEN the user inputs a valid Optical_Resolution value and Calibration_Curve parameters (slope and intercept) for an analyte, THE Baseline_Calculator SHALL compute the maximum OD value and its corresponding maximum measurable concentration based on the Optical_Resolution and the analyte's Calibration_Curve parameters
4. WHEN computing baseline specifications, THE Baseline_Calculator SHALL calculate the minimum concentration increment distinguishable at the given Optical_Resolution using the formula: ΔConcentration = Optical_Resolution / Slope
5. WHEN baseline computation completes successfully for an analyte, THE Baseline_Calculator SHALL output the computed Baseline_Spec including: Minimum_Slope, LoD, maximum concentration, Reportable_Range, and the minimum TAE achievable at the given Optical_Resolution, with concentration values rounded to 4 significant figures
6. IF the computed Minimum_Slope for an analyte is below 0.001 OD per unit concentration, THEN THE Baseline_Calculator SHALL flag the analyte as requiring higher optical resolution or alternative detection method
7. IF the user inputs an Optical_Resolution value outside the range of 0.001 to 0.1 OD or a non-positive value, THEN THE Baseline_Calculator SHALL reject the input and display an error message indicating the acceptable input range

### Requirement 2: 校正曲線模型分析

**User Story:** 作為分析儀設計工程師，我想要系統評估不同校正曲線模型對各 analyte 的適用性，以便選擇最佳的 OD-濃度轉換方程式。

#### Acceptance Criteria

1. THE Baseline_Calculator SHALL support the following Curve_Model types for OD-to-concentration conversion: Linear (OD = a × C + b), Quadratic (OD = a × C² + b × C + c), and Logarithmic (OD = a × ln(C) + b)
2. WHEN an analyte's concentration-OD data points are provided with at least 4 distinct concentration levels within the Reportable_Range, THE Baseline_Calculator SHALL fit each supported Curve_Model and report the goodness-of-fit (R² value) for each model
3. THE Baseline_Calculator SHALL recommend the Curve_Model with the fewest parameters (preference order: Linear (2 parameters), Logarithmic (2 parameters), Quadratic (3 parameters)) among those that achieve an R² value of 0.995 or higher for each analyte
4. WHEN a Logarithmic or Quadratic model is selected, THE Baseline_Calculator SHALL compute the effective slope (first derivative dOD/dC) at the Reportable_Range minimum concentration and at the Reportable_Range maximum concentration
5. WHEN model fitting is completed for an analyte, THE Baseline_Calculator SHALL identify the concentration range where linearity holds (deviation from linear fit is within the Optical_Resolution) and separately report the range where non-linear correction is required
6. IF none of the supported models achieves R² of 0.995 or higher, THEN THE Baseline_Calculator SHALL suggest using a multi-segment piecewise model with no more than 4 segments and report the breakpoint concentrations
7. IF fewer than 4 distinct concentration-OD data points are provided for an analyte, THEN THE Baseline_Calculator SHALL reject the fitting request and report an error message indicating the minimum number of data points required

### Requirement 3: 影響因子分析

**User Story:** 作為分析儀設計工程師，我想要了解哪些因子會影響 OD-濃度關係，以便在設計規格時納入這些變異來源。

#### Acceptance Criteria

1. THE Baseline_Calculator SHALL quantify the contribution of each of the following Influencing_Factors to measurement uncertainty in baseline specification calculations: wavelength selection, optical path length, temperature variation, reagent stability, and matrix effects, expressing each factor's contribution as a percentage of the total combined uncertainty
2. WHEN temperature variation range is specified, THE Baseline_Calculator SHALL compute the OD drift per degree Celsius and express its impact as the resulting concentration error (in concentration units and as a percentage of the measured concentration) for each analyte
3. WHEN optical path length is specified, THE Baseline_Calculator SHALL apply Beer-Lambert Law (A = ε × l × C) to scale the expected OD range proportionally
4. THE Baseline_Calculator SHALL compute a combined uncertainty budget incorporating all specified Influencing_Factors using root-sum-square (RSS) combination and express the total uncertainty as a percentage of the measured concentration
5. WHEN a reagent stability period is specified in days, THE Baseline_Calculator SHALL estimate the maximum OD baseline drift over that period and express its effect as the additional TAE contribution in percentage points added to the baseline TAE
6. THE Baseline_Calculator SHALL output a sensitivity analysis table containing the following columns for each Influencing_Factor: factor name, individual uncertainty contribution (%), rank order by contribution magnitude, and the concentration range most affected
7. IF one or more Influencing_Factors lack sufficient input data to compute their contribution, THEN THE Baseline_Calculator SHALL exclude the incomplete factor from the combined uncertainty calculation, include it in the output with a status indicating missing data, and display a warning listing the excluded factors

### Requirement 4: 物種特異性檢測指標數據

**User Story:** 作為獸醫臨床病理師，我想要依物種查看各 analyte 的檢測範圍與參考值，以便設計針對特定動物種類的最適檢測規格。

#### Acceptance Criteria

1. THE Spec_Catalog SHALL store species-specific Reference_Interval, Cut-off_Value, and clinically relevant concentration range (defined as the interval from the lowest expected pathological low to the highest expected pathological high for that species) for each analyte, classified by Species (Dog, Cat, Horse, Avian)
2. WHEN computing Baseline_Spec for an analyte, THE Baseline_Calculator SHALL set the Reportable_Range to span at minimum from 0.5× the lower bound to 2.0× the upper bound of the selected species' clinically relevant concentration range
3. THE Spec_Catalog SHALL store the following analytes at minimum: ALB, BUN, CREA, GLU, ALT, AST, ALP, TP, TBIL, Ca, P, Na, K, Cl, CHOL, TRIG, GGT, LDH, CK, and Amylase, each with Reference_Interval, Cut-off_Value, and clinically relevant concentration range defined for all four supported species
4. WHILE the user has selected a specific species, THE Baseline_Calculator SHALL compute Reportable_Range, required analytical sensitivity (lowest measurable concentration), and required linearity range using only that species' concentration range and Reference_Interval
5. WHERE a species has a clinically relevant concentration range whose upper bound differs by a factor of 3.0 or more from the highest upper bound among the other supported species for the same analyte, THE Spec_Catalog SHALL flag that analyte-species combination as requiring species-specific calibration curve design
6. IF Reference_Interval, Cut-off_Value, or clinically relevant concentration range data is missing for a species-analyte combination, THEN THE Spec_Catalog SHALL indicate that the analyte is unavailable for baseline computation for that species and THE Baseline_Calculator SHALL exclude that analyte from computed results

### Requirement 5: 廠商規格數據收錄與比較

**User Story:** 作為分析儀設計工程師，我想要參考現有廠商分析儀的規格數據，以便評估自身設計的競爭力與合理性。

#### Acceptance Criteria

1. THE Spec_Catalog SHALL store analyzer specification records containing: manufacturer name (maximum 100 characters), model name (maximum 100 characters), analyzer category (biochemistry, immunology, hematology), optical specifications (wavelength in nm, resolution in OD units, path length in mm), and publication date
2. WHEN a new analyzer specification is added, THE Spec_Catalog SHALL validate that the record includes at least one analyte with its associated TAE, LoD, and Reportable_Range values
3. IF a new analyzer specification fails validation due to missing required fields or missing analyte data, THEN THE Spec_Catalog SHALL reject the record and display an error message indicating which required fields are absent
4. THE Spec_Catalog SHALL support specifications from at least IDEXX, Heska, Abaxis/Zoetis, Sysmex, and Horiba
5. WHEN the user selects two or more analyzer models (maximum 10) for comparison, THE Comparison_Engine SHALL generate a side-by-side table showing metrics (TAE, LoD, LoQ, Reportable_Range, CV_Percent) for each shared analyte
6. IF the user selects models for comparison and no shared analytes exist among the selected models, THEN THE Comparison_Engine SHALL display a message indicating no common analytes were found and list the analytes available in each selected model
7. IF the user has a computed Baseline_Spec available, THEN THE Comparison_Engine SHALL include the Baseline_Spec as a column in comparison tables to benchmark against existing analyzers
8. IF the user's computed Baseline_Spec TAE for a given analyte exceeds a reference analyzer's TAE for the same analyte, THEN THE Comparison_Engine SHALL visually mark the analyte row with a warning indicator and display the numeric difference between the two TAE values along with the Influencing_Factors that most contribute to the user's TAE

### Requirement 6: 文獻數據整合

**User Story:** 作為獸醫臨床病理研究者，我想要系統整合同行評審文獻中的物種特異性數據，以便補強廠商規格之外的臨床參考資訊。

#### Acceptance Criteria

1. THE Spec_Catalog SHALL accept data entries sourced from peer-reviewed veterinary pathology and clinical pathology literature, requiring at minimum: analyte name, species, measured value or range, unit of measurement, and a valid citation
2. WHEN a literature-sourced data entry is stored, THE Spec_Catalog SHALL record the full citation including authors, title, journal, year, volume, and either pages or DOI (or both when available)
3. THE Spec_Catalog SHALL distinguish literature-sourced data from manufacturer-sourced data through a source type indicator on every data entry
4. IF a literature-sourced value range for a given analyte and species overlaps less than 50% with the manufacturer-specified range, or differs in unit or methodology, THEN THE Spec_Catalog SHALL retain both values and attach an Uncertainty_Note identifying which fields differ and the magnitude of divergence
5. THE Spec_Catalog SHALL store Reference_Interval data from literature including: numeric sample size (minimum 10 subjects), breed composition as a list of breeds with subject count per breed, age range expressed as minimum and maximum age with unit, and sex distribution as count per sex category
6. IF a literature-sourced data entry is missing one or more mandatory fields (analyte name, species, measured value or range, unit, or citation), THEN THE Spec_Catalog SHALL reject the entry and indicate which mandatory fields are absent
7. WHEN a literature-sourced data entry duplicates an existing entry for the same analyte, species, and citation, THE Spec_Catalog SHALL reject the duplicate entry and indicate that a matching record already exists

### Requirement 7: 結構化表格輸出與資料標註

**User Story:** 作為獸醫實驗室專業人員，我想要以結構化表格檢視計算結果與比較數據，並清楚看到資料來源與不確定性標註。

#### Acceptance Criteria

1. THE Comparison_Engine SHALL present results in a tabular format with columns for: analyte, species, Curve_Model type, Minimum_Slope, LoD, LoQ, Reportable_Range, TAE, CV_Percent, and Data_Source
2. WHEN displaying a table, THE Comparison_Engine SHALL include a footnote section listing all Data_Source citations referenced in the table
3. WHEN a metric value has an associated Uncertainty_Note, THE Comparison_Engine SHALL display a superscript numeric indicator next to the value that corresponds to a numbered entry in the footnote section containing the Uncertainty_Note text
4. THE Comparison_Engine SHALL allow the user to export results in at least two formats: CSV and PDF
5. WHEN exporting, THE Comparison_Engine SHALL include all Data_Source citations, Uncertainty_Note annotations, and computation parameters (Optical_Resolution, Curve_Model used) in the exported file
6. IF the query or comparison yields no results to display, THEN THE Comparison_Engine SHALL display a message indicating that no matching data was found and shall not render an empty table
7. IF an export operation fails, THEN THE Comparison_Engine SHALL display an error message indicating the failure reason and shall retain the current table view and all user selections without data loss

### Requirement 8: 數據檢索與篩選

**User Story:** 作為獸醫實驗室專業人員，我想要透過多條件篩選快速找到所需數據，以便有效率地取得特定規格資訊。

#### Acceptance Criteria

1. THE Spec_Catalog SHALL support filtering by any combination of: manufacturer, analyzer model, analyzer category, species, analyte name, and Curve_Model type
2. WHEN multiple filter criteria are applied simultaneously, THE Spec_Catalog SHALL return only records matching all specified criteria (AND logic) within 2 seconds of the filter being applied
3. THE Spec_Catalog SHALL support searching analytes by name with case-insensitive substring matching, returning all records whose analyte name contains the entered text when at least 1 character is provided
4. WHEN filter results are empty, THE Spec_Catalog SHALL display a message indicating no matching records and list which of the currently applied filter criteria returned zero matches
5. THE Spec_Catalog SHALL allow the user to sort results by any numeric metric column (Minimum_Slope, LoD, LoQ, Reportable_Range bounds, TAE, CV_Percent) in ascending or descending order
6. WHEN the user activates a reset action, THE Spec_Catalog SHALL clear all active filter criteria and search text, and display the full unfiltered record set
