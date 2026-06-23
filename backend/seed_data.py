"""Seed data script for populating species references and analyzer specs.

Populates SpeciesReference table with 30 analytes × 4 species reference intervals,
and AnalyzerSpec/AnalyteSpec records for 5 manufacturers.

Run via: python -m backend.seed_data
"""

from datetime import date

from backend.models import (
    Base,
    engine,
    SessionLocal,
    SpeciesReference,
    AnalyzerSpec,
    AnalyteSpec,
    Species,
    AnalyzerCategory,
    DataSource,
)
from backend.services.spec_catalog import update_calibration_flags


# =============================================================================
# Species Reference Data: 30 analytes (20 biochemistry + 10 immunology) × 4 species
# Format: (analyte, species, ref_low, ref_high, cutoff, clin_low, clin_high, unit,
#           clinical_tea_goal, tea_source, optimal_wavelength_nm)
# TEa values based on ASVCP guidelines (Harr et al. 2013, Vet Clin Pathol 42:424-436)
# and biological variation data where available.
# =============================================================================

SPECIES_REFERENCE_DATA = [
    # =========================================================================
    # BIOCHEMISTRY ANALYTES (20 analytes)
    # =========================================================================
    # --- ALB (Albumin) — TEa: 10% (ASVCP), BCG method 630 nm ---
    ("ALB", Species.DOG, 2.5, 4.4, 2.0, 1.0, 5.5, "g/dL", 10.0, "ASVCP", 630.0),
    ("ALB", Species.CAT, 2.5, 3.9, 2.0, 1.0, 5.0, "g/dL", 10.0, "ASVCP", 630.0),
    ("ALB", Species.HORSE, 2.6, 3.7, 2.0, 1.0, 5.0, "g/dL", 10.0, "ASVCP", 630.0),
    ("ALB", Species.AVIAN, 1.0, 2.5, 0.8, 0.4, 3.5, "g/dL", 12.0, "biological_variation", 630.0),
    # --- BUN (Blood Urea Nitrogen) — TEa: 20% (ASVCP), Urease/GLDH 340 nm ---
    ("BUN", Species.DOG, 7.0, 27.0, 35.0, 3.0, 130.0, "mg/dL", 20.0, "ASVCP", 340.0),
    ("BUN", Species.CAT, 16.0, 36.0, 45.0, 5.0, 150.0, "mg/dL", 20.0, "ASVCP", 340.0),
    ("BUN", Species.HORSE, 10.0, 27.0, 35.0, 4.0, 100.0, "mg/dL", 20.0, "ASVCP", 340.0),
    ("BUN", Species.AVIAN, 0.5, 5.0, 8.0, 0.1, 30.0, "mg/dL", 25.0, "biological_variation", 340.0),
    # --- CREA (Creatinine) — TEa: 20% (ASVCP), Jaffe 510 nm ---
    ("CREA", Species.DOG, 0.5, 1.5, 2.0, 0.2, 15.0, "mg/dL", 20.0, "ASVCP", 510.0),
    ("CREA", Species.CAT, 0.8, 2.4, 3.0, 0.3, 18.0, "mg/dL", 20.0, "ASVCP", 510.0),
    ("CREA", Species.HORSE, 1.0, 2.0, 3.0, 0.4, 12.0, "mg/dL", 20.0, "ASVCP", 510.0),
    ("CREA", Species.AVIAN, 0.1, 0.4, 0.6, 0.05, 2.0, "mg/dL", 25.0, "biological_variation", 510.0),
    # --- GLU (Glucose) — TEa: 10% (ASVCP), Hexokinase 340 nm ---
    ("GLU", Species.DOG, 65.0, 120.0, 150.0, 30.0, 600.0, "mg/dL", 10.0, "ASVCP", 340.0),
    ("GLU", Species.CAT, 70.0, 150.0, 180.0, 30.0, 700.0, "mg/dL", 10.0, "ASVCP", 340.0),
    ("GLU", Species.HORSE, 60.0, 110.0, 140.0, 25.0, 500.0, "mg/dL", 10.0, "ASVCP", 340.0),
    ("GLU", Species.AVIAN, 200.0, 450.0, 500.0, 100.0, 800.0, "mg/dL", 12.0, "biological_variation", 340.0),
    # --- ALT (Alanine Aminotransferase) — TEa: 25% (ASVCP), 340 nm ---
    ("ALT", Species.DOG, 10.0, 120.0, 200.0, 5.0, 2000.0, "U/L", 25.0, "ASVCP", 340.0),
    ("ALT", Species.CAT, 12.0, 130.0, 200.0, 5.0, 1500.0, "U/L", 25.0, "ASVCP", 340.0),
    ("ALT", Species.HORSE, 3.0, 23.0, 40.0, 1.0, 200.0, "U/L", 30.0, "ASVCP", 340.0),
    ("ALT", Species.AVIAN, 5.0, 40.0, 60.0, 2.0, 300.0, "U/L", 30.0, "biological_variation", 340.0),
    # --- AST (Aspartate Aminotransferase) — TEa: 20% (ASVCP), 340 nm ---
    ("AST", Species.DOG, 16.0, 40.0, 60.0, 5.0, 500.0, "U/L", 20.0, "ASVCP", 340.0),
    ("AST", Species.CAT, 12.0, 40.0, 60.0, 5.0, 500.0, "U/L", 20.0, "ASVCP", 340.0),
    ("AST", Species.HORSE, 175.0, 340.0, 500.0, 100.0, 2000.0, "U/L", 20.0, "ASVCP", 340.0),
    ("AST", Species.AVIAN, 100.0, 350.0, 500.0, 50.0, 1500.0, "U/L", 25.0, "biological_variation", 340.0),
    # --- ALP (Alkaline Phosphatase) — TEa: 25% (ASVCP), 405 nm ---
    ("ALP", Species.DOG, 20.0, 200.0, 300.0, 5.0, 5000.0, "U/L", 25.0, "ASVCP", 405.0),
    ("ALP", Species.CAT, 10.0, 90.0, 150.0, 3.0, 1000.0, "U/L", 25.0, "ASVCP", 405.0),
    ("ALP", Species.HORSE, 100.0, 300.0, 450.0, 50.0, 2000.0, "U/L", 25.0, "ASVCP", 405.0),
    ("ALP", Species.AVIAN, 30.0, 180.0, 250.0, 10.0, 1200.0, "U/L", 30.0, "biological_variation", 405.0),
    # --- TP (Total Protein) — TEa: 10% (ASVCP), Biuret 540 nm ---
    ("TP", Species.DOG, 5.5, 7.5, 8.5, 3.0, 12.0, "g/dL", 10.0, "ASVCP", 540.0),
    ("TP", Species.CAT, 5.7, 8.0, 9.0, 3.0, 12.0, "g/dL", 10.0, "ASVCP", 540.0),
    ("TP", Species.HORSE, 5.7, 7.9, 9.0, 3.5, 11.0, "g/dL", 10.0, "ASVCP", 540.0),
    ("TP", Species.AVIAN, 3.0, 5.5, 6.5, 1.5, 8.0, "g/dL", 12.0, "biological_variation", 540.0),
    # --- TBIL (Total Bilirubin) — TEa: 30% (ASVCP), DPD 540 nm ---
    ("TBIL", Species.DOG, 0.1, 0.5, 1.0, 0.0, 15.0, "mg/dL", 30.0, "ASVCP", 540.0),
    ("TBIL", Species.CAT, 0.1, 0.4, 0.8, 0.0, 12.0, "mg/dL", 30.0, "ASVCP", 540.0),
    ("TBIL", Species.HORSE, 1.0, 3.0, 5.0, 0.5, 20.0, "mg/dL", 30.0, "ASVCP", 540.0),
    ("TBIL", Species.AVIAN, 0.0, 0.2, 0.5, 0.0, 3.0, "mg/dL", 35.0, "biological_variation", 540.0),
    # --- Ca (Calcium) — TEa: 5% (ASVCP, strict), Arsenazo III 660 nm ---
    ("Ca", Species.DOG, 8.9, 11.4, 12.5, 5.0, 18.0, "mg/dL", 5.0, "ASVCP", 660.0),
    ("Ca", Species.CAT, 8.8, 11.9, 13.0, 5.0, 18.0, "mg/dL", 5.0, "ASVCP", 660.0),
    ("Ca", Species.HORSE, 11.0, 13.5, 15.0, 7.0, 18.0, "mg/dL", 5.0, "ASVCP", 660.0),
    ("Ca", Species.AVIAN, 8.0, 12.0, 14.0, 4.0, 25.0, "mg/dL", 6.0, "biological_variation", 660.0),
    # --- P (Phosphorus) — TEa: 10% (ASVCP), Molybdate 340 nm ---
    ("P", Species.DOG, 2.5, 6.0, 8.0, 1.0, 15.0, "mg/dL", 10.0, "ASVCP", 340.0),
    ("P", Species.CAT, 3.0, 6.8, 9.0, 1.5, 18.0, "mg/dL", 10.0, "ASVCP", 340.0),
    ("P", Species.HORSE, 2.3, 4.7, 6.5, 1.0, 12.0, "mg/dL", 10.0, "ASVCP", 340.0),
    ("P", Species.AVIAN, 3.0, 6.5, 8.5, 1.0, 15.0, "mg/dL", 12.0, "biological_variation", 340.0),
    # --- Na (Sodium) — TEa: 2% (ASVCP, very strict), ISE (not photometric) ---
    ("Na", Species.DOG, 139.0, 154.0, 160.0, 120.0, 180.0, "mEq/L", 2.0, "ASVCP", None),
    ("Na", Species.CAT, 147.0, 156.0, 165.0, 125.0, 180.0, "mEq/L", 2.0, "ASVCP", None),
    ("Na", Species.HORSE, 132.0, 146.0, 155.0, 115.0, 170.0, "mEq/L", 2.0, "ASVCP", None),
    ("Na", Species.AVIAN, 138.0, 160.0, 170.0, 120.0, 185.0, "mEq/L", 3.0, "biological_variation", None),
    # --- K (Potassium) — TEa: 5.4% (ASVCP), ISE (not photometric) ---
    ("K", Species.DOG, 3.6, 5.5, 6.5, 2.5, 9.0, "mEq/L", 5.4, "ASVCP", None),
    ("K", Species.CAT, 3.5, 5.8, 7.0, 2.5, 10.0, "mEq/L", 5.4, "ASVCP", None),
    ("K", Species.HORSE, 2.6, 4.7, 6.0, 1.5, 8.0, "mEq/L", 5.4, "ASVCP", None),
    ("K", Species.AVIAN, 2.5, 4.5, 5.5, 1.5, 7.0, "mEq/L", 6.0, "biological_variation", None),
    # --- Cl (Chloride) — TEa: 5% (ASVCP), ISE (not photometric) ---
    ("Cl", Species.DOG, 102.0, 120.0, 130.0, 85.0, 145.0, "mEq/L", 5.0, "ASVCP", None),
    ("Cl", Species.CAT, 107.0, 120.0, 130.0, 90.0, 145.0, "mEq/L", 5.0, "ASVCP", None),
    ("Cl", Species.HORSE, 96.0, 105.0, 115.0, 80.0, 130.0, "mEq/L", 5.0, "ASVCP", None),
    ("Cl", Species.AVIAN, 100.0, 120.0, 130.0, 80.0, 145.0, "mEq/L", 5.0, "biological_variation", None),
    # --- CHOL (Cholesterol) — TEa: 15% (ASVCP), CHOD-PAP 510 nm ---
    ("CHOL", Species.DOG, 135.0, 270.0, 350.0, 80.0, 600.0, "mg/dL", 15.0, "ASVCP", 510.0),
    ("CHOL", Species.CAT, 90.0, 205.0, 280.0, 50.0, 500.0, "mg/dL", 15.0, "ASVCP", 510.0),
    ("CHOL", Species.HORSE, 75.0, 150.0, 200.0, 40.0, 400.0, "mg/dL", 15.0, "ASVCP", 510.0),
    ("CHOL", Species.AVIAN, 100.0, 300.0, 400.0, 50.0, 600.0, "mg/dL", 18.0, "biological_variation", 510.0),
    # --- TRIG (Triglycerides) — TEa: 25% (ASVCP), GPO-PAP 510 nm ---
    ("TRIG", Species.DOG, 50.0, 150.0, 200.0, 20.0, 1000.0, "mg/dL", 25.0, "ASVCP", 510.0),
    ("TRIG", Species.CAT, 25.0, 120.0, 180.0, 10.0, 800.0, "mg/dL", 25.0, "ASVCP", 510.0),
    ("TRIG", Species.HORSE, 10.0, 50.0, 80.0, 5.0, 500.0, "mg/dL", 25.0, "ASVCP", 510.0),
    ("TRIG", Species.AVIAN, 50.0, 200.0, 300.0, 20.0, 800.0, "mg/dL", 30.0, "biological_variation", 510.0),
    # --- GGT (Gamma-Glutamyl Transferase) — TEa: 22% (ASVCP), 405 nm ---
    ("GGT", Species.DOG, 0.0, 14.0, 20.0, 0.0, 200.0, "U/L", 22.0, "ASVCP", 405.0),
    ("GGT", Species.CAT, 0.0, 6.0, 10.0, 0.0, 100.0, "U/L", 22.0, "ASVCP", 405.0),
    ("GGT", Species.HORSE, 8.0, 27.0, 40.0, 2.0, 300.0, "U/L", 22.0, "ASVCP", 405.0),
    ("GGT", Species.AVIAN, 0.0, 10.0, 15.0, 0.0, 80.0, "U/L", 25.0, "biological_variation", 405.0),
    # --- LDH (Lactate Dehydrogenase) — TEa: 20% (ASVCP), 340 nm ---
    ("LDH", Species.DOG, 45.0, 233.0, 350.0, 20.0, 2000.0, "U/L", 20.0, "ASVCP", 340.0),
    ("LDH", Species.CAT, 50.0, 250.0, 350.0, 20.0, 1500.0, "U/L", 20.0, "ASVCP", 340.0),
    ("LDH", Species.HORSE, 162.0, 412.0, 600.0, 80.0, 3000.0, "U/L", 20.0, "ASVCP", 340.0),
    ("LDH", Species.AVIAN, 150.0, 450.0, 600.0, 50.0, 5000.0, "U/L", 25.0, "biological_variation", 340.0),
    # --- CK (Creatine Kinase) — TEa: 30% (ASVCP), 340 nm ---
    ("CK", Species.DOG, 50.0, 200.0, 350.0, 10.0, 10000.0, "U/L", 30.0, "ASVCP", 340.0),
    ("CK", Species.CAT, 64.0, 440.0, 600.0, 20.0, 8000.0, "U/L", 30.0, "ASVCP", 340.0),
    ("CK", Species.HORSE, 100.0, 470.0, 700.0, 30.0, 50000.0, "U/L", 30.0, "ASVCP", 340.0),
    ("CK", Species.AVIAN, 100.0, 500.0, 800.0, 30.0, 15000.0, "U/L", 35.0, "biological_variation", 340.0),
    # --- Amylase — TEa: 20% (ASVCP), EPS 405 nm ---
    ("Amylase", Species.DOG, 290.0, 1125.0, 1500.0, 100.0, 5000.0, "U/L", 20.0, "ASVCP", 405.0),
    ("Amylase", Species.CAT, 500.0, 1500.0, 2000.0, 200.0, 6000.0, "U/L", 20.0, "ASVCP", 405.0),
    ("Amylase", Species.HORSE, 3.0, 15.0, 25.0, 1.0, 100.0, "U/L", 25.0, "ASVCP", 405.0),
    ("Amylase", Species.AVIAN, 200.0, 800.0, 1200.0, 50.0, 3000.0, "U/L", 25.0, "biological_variation", 405.0),

    # =========================================================================
    # IMMUNOLOGY (IMMUNOASSAY) ANALYTES (10 analytes)
    # TEa goals from ASVCP/literature for veterinary immunoassays
    # =========================================================================
    # --- T4 (Thyroxine) — TEa: 20% (ASVCP), ELISA 450 nm ---
    ("T4", Species.DOG, 1.0, 4.0, 2.0, 0.5, 8.0, "\u03bcg/dL", 20.0, "ASVCP", 450.0),
    ("T4", Species.CAT, 1.0, 4.5, 2.5, 0.5, 10.0, "\u03bcg/dL", 20.0, "ASVCP", 450.0),
    ("T4", Species.HORSE, 1.0, 3.5, 2.0, 0.3, 6.0, "\u03bcg/dL", 20.0, "ASVCP", 450.0),
    ("T4", Species.AVIAN, 0.5, 3.0, 1.5, 0.1, 5.0, "\u03bcg/dL", 25.0, "biological_variation", 450.0),
    # --- fT4 (Free T4) — TEa: 25% (ASVCP), ELISA 450 nm ---
    ("fT4", Species.DOG, 0.6, 2.0, 1.0, 0.2, 5.0, "ng/dL", 25.0, "ASVCP", 450.0),
    ("fT4", Species.CAT, 0.7, 2.5, 1.2, 0.3, 6.0, "ng/dL", 25.0, "ASVCP", 450.0),
    ("fT4", Species.HORSE, 0.5, 1.8, 0.8, 0.1, 4.0, "ng/dL", 25.0, "ASVCP", 450.0),
    ("fT4", Species.AVIAN, 0.3, 1.5, 0.7, 0.1, 3.0, "ng/dL", 30.0, "biological_variation", 450.0),
    # --- TSH (Thyroid Stimulating Hormone) — TEa: 25%, ELISA 450 nm ---
    ("TSH", Species.DOG, 0.05, 0.40, 0.50, 0.01, 1.0, "ng/mL", 25.0, "ASVCP", 450.0),
    ("TSH", Species.CAT, 0.05, 0.35, 0.45, 0.01, 0.8, "ng/mL", 25.0, "ASVCP", 450.0),
    ("TSH", Species.HORSE, 0.03, 0.30, 0.40, 0.01, 0.7, "ng/mL", 25.0, "ASVCP", 450.0),
    # TSH not clinically relevant for Avian
    # --- Cortisol — TEa: 25% (ASVCP), ELISA 450 nm ---
    ("Cortisol", Species.DOG, 1.0, 5.0, 6.0, 0.5, 20.0, "\u03bcg/dL", 25.0, "ASVCP", 450.0),
    ("Cortisol", Species.CAT, 0.5, 4.0, 5.0, 0.2, 15.0, "\u03bcg/dL", 25.0, "ASVCP", 450.0),
    ("Cortisol", Species.HORSE, 2.0, 8.0, 10.0, 1.0, 30.0, "\u03bcg/dL", 25.0, "ASVCP", 450.0),
    # Cortisol not clinically standard for Avian
    # --- Progesterone — TEa: 30%, ELISA 450 nm ---
    ("Progesterone", Species.DOG, 0.2, 2.0, 5.0, 0.1, 40.0, "ng/mL", 30.0, "ASVCP", 450.0),
    ("Progesterone", Species.CAT, 0.1, 1.0, 3.0, 0.05, 20.0, "ng/mL", 30.0, "ASVCP", 450.0),
    ("Progesterone", Species.HORSE, 0.5, 15.0, 20.0, 0.2, 50.0, "ng/mL", 30.0, "ASVCP", 450.0),
    # Progesterone not clinically standard for Avian
    # --- cTSH (canine TSH) — TEa: 25%, ELISA 450 nm ---
    ("cTSH", Species.DOG, 0.05, 0.42, 0.50, 0.01, 1.0, "ng/mL", 25.0, "ASVCP", 450.0),
    # cTSH is canine-specific only
    # --- Spec cPL (canine Pancreatic Lipase) — TEa: 30%, ELISA 450 nm ---
    ("Spec cPL", Species.DOG, 0.0, 200.0, 400.0, 0.0, 2000.0, "\u03bcg/L", 30.0, "ASVCP", 450.0),
    # Spec cPL is canine-specific only
    # --- TLI (Trypsin-Like Immunoreactivity) — TEa: 25%, ELISA 450 nm ---
    ("TLI", Species.DOG, 5.0, 35.0, 40.0, 2.0, 100.0, "\u03bcg/L", 25.0, "ASVCP", 450.0),
    ("TLI", Species.CAT, 12.0, 82.0, 100.0, 5.0, 200.0, "\u03bcg/L", 25.0, "ASVCP", 450.0),
    # TLI not clinically standard for Horse/Avian
    # --- CRP (C-Reactive Protein) — TEa: 30%, immunoturbidimetric 570 nm ---
    ("CRP", Species.DOG, 0.0, 10.0, 20.0, 0.0, 200.0, "mg/L", 30.0, "ASVCP", 570.0),
    # CRP primarily used in dogs
    # --- SAA (Serum Amyloid A) — TEa: 30%, immunoturbidimetric 570 nm ---
    ("SAA", Species.HORSE, 0.0, 20.0, 30.0, 0.0, 3000.0, "mg/L", 30.0, "ASVCP", 570.0),
    ("SAA", Species.CAT, 0.0, 5.0, 10.0, 0.0, 200.0, "mg/L", 30.0, "ASVCP", 570.0),
    # SAA primarily used in horses and cats
]


# =============================================================================
# Analyzer Specs Data: 5 manufacturers with representative analyte specs
# =============================================================================

ANALYZER_SPECS_DATA = [
    # --- IDEXX Catalyst One ---
    {
        "manufacturer": "IDEXX",
        "model_name": "Catalyst One",
        "category": AnalyzerCategory.BIOCHEMISTRY,
        "wavelength_nm": 340.0,
        "resolution_od": 0.005,
        "path_length_mm": 10.0,
        "publication_date": date(2022, 6, 15),
        "analyte_specs": [
            {"analyte_name": "ALB", "species": Species.DOG, "tae_percent": 10.0,
             "lod": 0.5, "loq": 1.0, "reportable_range_low": 0.5, "reportable_range_high": 8.0,
             "cv_percent": 2.5, "data_source": DataSource.MANUFACTURER},
            {"analyte_name": "BUN", "species": Species.DOG, "tae_percent": 12.0,
             "lod": 2.0, "loq": 5.0, "reportable_range_low": 2.0, "reportable_range_high": 180.0,
             "cv_percent": 3.0, "data_source": DataSource.MANUFACTURER},
            {"analyte_name": "CREA", "species": Species.DOG, "tae_percent": 15.0,
             "lod": 0.2, "loq": 0.4, "reportable_range_low": 0.2, "reportable_range_high": 25.0,
             "cv_percent": 2.8, "data_source": DataSource.MANUFACTURER},
            {"analyte_name": "GLU", "species": Species.DOG, "tae_percent": 10.0,
             "lod": 10.0, "loq": 20.0, "reportable_range_low": 10.0, "reportable_range_high": 750.0,
             "cv_percent": 2.0, "data_source": DataSource.MANUFACTURER},
            {"analyte_name": "ALT", "species": Species.DOG, "tae_percent": 20.0,
             "lod": 3.0, "loq": 5.0, "reportable_range_low": 3.0, "reportable_range_high": 2500.0,
             "cv_percent": 3.5, "data_source": DataSource.MANUFACTURER},
            {"analyte_name": "ALP", "species": Species.DOG, "tae_percent": 20.0,
             "lod": 5.0, "loq": 10.0, "reportable_range_low": 5.0, "reportable_range_high": 6000.0,
             "cv_percent": 4.0, "data_source": DataSource.MANUFACTURER},
            {"analyte_name": "Ca", "species": Species.DOG, "tae_percent": 8.0,
             "lod": 1.0, "loq": 2.0, "reportable_range_low": 1.0, "reportable_range_high": 20.0,
             "cv_percent": 1.5, "data_source": DataSource.MANUFACTURER},
        ],
    },
    # --- Heska Element DC5X ---
    {
        "manufacturer": "Heska",
        "model_name": "Element DC5X",
        "category": AnalyzerCategory.BIOCHEMISTRY,
        "wavelength_nm": 405.0,
        "resolution_od": 0.008,
        "path_length_mm": 8.0,
        "publication_date": date(2023, 1, 10),
        "analyte_specs": [
            {"analyte_name": "ALB", "species": Species.CAT, "tae_percent": 11.0,
             "lod": 0.4, "loq": 0.9, "reportable_range_low": 0.4, "reportable_range_high": 7.5,
             "cv_percent": 2.8, "data_source": DataSource.MANUFACTURER},
            {"analyte_name": "CREA", "species": Species.CAT, "tae_percent": 14.0,
             "lod": 0.3, "loq": 0.5, "reportable_range_low": 0.3, "reportable_range_high": 30.0,
             "cv_percent": 3.2, "data_source": DataSource.MANUFACTURER},
            {"analyte_name": "GLU", "species": Species.CAT, "tae_percent": 10.0,
             "lod": 8.0, "loq": 15.0, "reportable_range_low": 8.0, "reportable_range_high": 800.0,
             "cv_percent": 2.2, "data_source": DataSource.MANUFACTURER},
            {"analyte_name": "ALT", "species": Species.CAT, "tae_percent": 18.0,
             "lod": 4.0, "loq": 8.0, "reportable_range_low": 4.0, "reportable_range_high": 2000.0,
             "cv_percent": 3.8, "data_source": DataSource.MANUFACTURER},
            {"analyte_name": "TP", "species": Species.CAT, "tae_percent": 8.0,
             "lod": 0.5, "loq": 1.0, "reportable_range_low": 0.5, "reportable_range_high": 15.0,
             "cv_percent": 1.8, "data_source": DataSource.MANUFACTURER},
            {"analyte_name": "Na", "species": Species.CAT, "tae_percent": 5.0,
             "lod": 80.0, "loq": 100.0, "reportable_range_low": 80.0, "reportable_range_high": 200.0,
             "cv_percent": 1.2, "data_source": DataSource.MANUFACTURER},
        ],
    },
    # --- Abaxis/Zoetis VetScan VS2 ---
    {
        "manufacturer": "Abaxis/Zoetis",
        "model_name": "VetScan VS2",
        "category": AnalyzerCategory.BIOCHEMISTRY,
        "wavelength_nm": 590.0,
        "resolution_od": 0.010,
        "path_length_mm": 5.0,
        "publication_date": date(2021, 9, 20),
        "analyte_specs": [
            {"analyte_name": "BUN", "species": Species.HORSE, "tae_percent": 13.0,
             "lod": 2.5, "loq": 5.0, "reportable_range_low": 2.5, "reportable_range_high": 140.0,
             "cv_percent": 3.5, "data_source": DataSource.MANUFACTURER},
            {"analyte_name": "CREA", "species": Species.HORSE, "tae_percent": 16.0,
             "lod": 0.3, "loq": 0.6, "reportable_range_low": 0.3, "reportable_range_high": 20.0,
             "cv_percent": 3.0, "data_source": DataSource.MANUFACTURER},
            {"analyte_name": "AST", "species": Species.HORSE, "tae_percent": 15.0,
             "lod": 5.0, "loq": 10.0, "reportable_range_low": 5.0, "reportable_range_high": 3000.0,
             "cv_percent": 4.2, "data_source": DataSource.MANUFACTURER},
            {"analyte_name": "GGT", "species": Species.HORSE, "tae_percent": 18.0,
             "lod": 1.0, "loq": 3.0, "reportable_range_low": 1.0, "reportable_range_high": 400.0,
             "cv_percent": 4.5, "data_source": DataSource.MANUFACTURER},
            {"analyte_name": "CK", "species": Species.HORSE, "tae_percent": 22.0,
             "lod": 10.0, "loq": 20.0, "reportable_range_low": 10.0, "reportable_range_high": 60000.0,
             "cv_percent": 5.0, "data_source": DataSource.MANUFACTURER},
        ],
    },
    # --- Sysmex pocH-100iV (hematology - using biochem analytes for cross-ref) ---
    {
        "manufacturer": "Sysmex",
        "model_name": "pocH-100iV",
        "category": AnalyzerCategory.HEMATOLOGY,
        "wavelength_nm": 535.0,
        "resolution_od": 0.003,
        "path_length_mm": 12.0,
        "publication_date": date(2022, 3, 5),
        "analyte_specs": [
            {"analyte_name": "TP", "species": Species.DOG, "tae_percent": 9.0,
             "lod": 0.3, "loq": 0.8, "reportable_range_low": 0.3, "reportable_range_high": 14.0,
             "cv_percent": 2.0, "data_source": DataSource.MANUFACTURER},
            {"analyte_name": "ALB", "species": Species.CAT, "tae_percent": 12.0,
             "lod": 0.3, "loq": 0.7, "reportable_range_low": 0.3, "reportable_range_high": 7.0,
             "cv_percent": 2.5, "data_source": DataSource.MANUFACTURER},
            {"analyte_name": "GLU", "species": Species.DOG, "tae_percent": 11.0,
             "lod": 5.0, "loq": 12.0, "reportable_range_low": 5.0, "reportable_range_high": 700.0,
             "cv_percent": 2.3, "data_source": DataSource.MANUFACTURER},
            {"analyte_name": "CHOL", "species": Species.DOG, "tae_percent": 12.0,
             "lod": 20.0, "loq": 40.0, "reportable_range_low": 20.0, "reportable_range_high": 700.0,
             "cv_percent": 3.0, "data_source": DataSource.MANUFACTURER},
            {"analyte_name": "TRIG", "species": Species.DOG, "tae_percent": 15.0,
             "lod": 10.0, "loq": 20.0, "reportable_range_low": 10.0, "reportable_range_high": 1200.0,
             "cv_percent": 3.5, "data_source": DataSource.MANUFACTURER},
        ],
    },
    # --- Horiba Pentra C200 ---
    {
        "manufacturer": "Horiba",
        "model_name": "Pentra C200",
        "category": AnalyzerCategory.BIOCHEMISTRY,
        "wavelength_nm": 660.0,
        "resolution_od": 0.006,
        "path_length_mm": 10.0,
        "publication_date": date(2023, 4, 12),
        "analyte_specs": [
            {"analyte_name": "ALB", "species": Species.AVIAN, "tae_percent": 12.0,
             "lod": 0.2, "loq": 0.5, "reportable_range_low": 0.2, "reportable_range_high": 6.0,
             "cv_percent": 3.0, "data_source": DataSource.MANUFACTURER},
            {"analyte_name": "GLU", "species": Species.AVIAN, "tae_percent": 10.0,
             "lod": 15.0, "loq": 30.0, "reportable_range_low": 15.0, "reportable_range_high": 900.0,
             "cv_percent": 2.5, "data_source": DataSource.MANUFACTURER},
            {"analyte_name": "Ca", "species": Species.AVIAN, "tae_percent": 9.0,
             "lod": 0.5, "loq": 1.5, "reportable_range_low": 0.5, "reportable_range_high": 30.0,
             "cv_percent": 2.0, "data_source": DataSource.MANUFACTURER},
            {"analyte_name": "P", "species": Species.AVIAN, "tae_percent": 10.0,
             "lod": 0.5, "loq": 1.0, "reportable_range_low": 0.5, "reportable_range_high": 20.0,
             "cv_percent": 2.8, "data_source": DataSource.MANUFACTURER},
            {"analyte_name": "LDH", "species": Species.AVIAN, "tae_percent": 20.0,
             "lod": 10.0, "loq": 25.0, "reportable_range_low": 10.0, "reportable_range_high": 6000.0,
             "cv_percent": 4.5, "data_source": DataSource.MANUFACTURER},
            {"analyte_name": "CK", "species": Species.AVIAN, "tae_percent": 22.0,
             "lod": 8.0, "loq": 15.0, "reportable_range_low": 8.0, "reportable_range_high": 20000.0,
             "cv_percent": 5.2, "data_source": DataSource.MANUFACTURER},
        ],
    },
]


# =============================================================================
# Seed Functions
# =============================================================================


def seed_species_references(session) -> int:
    """Insert species reference data into the database.

    Returns:
        Number of records inserted.
    """
    count = 0
    for (analyte, species, ref_low, ref_high, cutoff,
         clin_low, clin_high, unit, tea_goal, tea_source,
         wavelength) in SPECIES_REFERENCE_DATA:
        ref = SpeciesReference(
            analyte_name=analyte,
            species=species,
            reference_interval_low=ref_low,
            reference_interval_high=ref_high,
            cutoff_value=cutoff,
            clinical_range_low=clin_low,
            clinical_range_high=clin_high,
            unit=unit,
            requires_species_specific_cal=False,
            clinical_tea_goal=tea_goal,
            tea_source=tea_source,
            optimal_wavelength_nm=wavelength,
        )
        session.add(ref)
        count += 1
    session.commit()
    return count


def seed_analyzer_specs(session) -> int:
    """Insert analyzer specifications and their analyte specs into the database.

    Returns:
        Number of analyzer records inserted.
    """
    count = 0
    for spec_data in ANALYZER_SPECS_DATA:
        analyzer = AnalyzerSpec(
            manufacturer=spec_data["manufacturer"],
            model_name=spec_data["model_name"],
            category=spec_data["category"],
            wavelength_nm=spec_data["wavelength_nm"],
            resolution_od=spec_data["resolution_od"],
            path_length_mm=spec_data["path_length_mm"],
            publication_date=spec_data["publication_date"],
        )
        for analyte_data in spec_data["analyte_specs"]:
            analyte_spec = AnalyteSpec(
                analyte_name=analyte_data["analyte_name"],
                species=analyte_data["species"],
                tae_percent=analyte_data["tae_percent"],
                lod=analyte_data["lod"],
                loq=analyte_data.get("loq"),
                reportable_range_low=analyte_data["reportable_range_low"],
                reportable_range_high=analyte_data["reportable_range_high"],
                cv_percent=analyte_data.get("cv_percent"),
                data_source=analyte_data["data_source"],
                uncertainty_note=analyte_data.get("uncertainty_note"),
            )
            analyzer.analyte_specs.append(analyte_spec)
        session.add(analyzer)
        count += 1
    session.commit()
    return count


def run_seed():
    """Main seed function: creates tables, inserts data, and updates calibration flags."""
    print("Creating database tables...")
    Base.metadata.create_all(bind=engine)

    session = SessionLocal()
    try:
        # Check if data already exists
        existing_refs = session.query(SpeciesReference).count()
        existing_analyzers = session.query(AnalyzerSpec).count()

        if existing_refs > 0 or existing_analyzers > 0:
            print(f"Database already contains {existing_refs} species references "
                  f"and {existing_analyzers} analyzer specs.")
            print("Clearing existing data for re-seed...")
            session.query(AnalyteSpec).delete()
            session.query(AnalyzerSpec).delete()
            session.query(SpeciesReference).delete()
            session.commit()

        # Seed species references
        print("Seeding species reference data (30 analytes, multiple species)...")
        ref_count = seed_species_references(session)
        print(f"  Inserted {ref_count} species reference records.")

        # Seed analyzer specs
        print("Seeding analyzer specifications (5 manufacturers)...")
        analyzer_count = seed_analyzer_specs(session)
        print(f"  Inserted {analyzer_count} analyzer spec records.")

        # Update calibration flags using 3.0x divergence check
        print("Running species-specific calibration flag computation...")
        updated = update_calibration_flags(session)
        print(f"  Updated {updated} calibration flags.")

        # Summary
        total_analyte_specs = session.query(AnalyteSpec).count()
        flagged = session.query(SpeciesReference).filter(
            SpeciesReference.requires_species_specific_cal.is_(True)
        ).count()
        print(f"\nSeed complete:")
        print(f"  Species references: {ref_count}")
        print(f"  Analyzer specs: {analyzer_count}")
        print(f"  Analyte specs: {total_analyte_specs}")
        print(f"  Calibration-flagged references: {flagged}")

    except Exception as e:
        session.rollback()
        print(f"Error during seeding: {e}")
        raise
    finally:
        session.close()


if __name__ == "__main__":
    run_seed()
