"""Application configuration for the Vet Lab Spec Analyzer backend."""

from pathlib import Path


# Base directory
BASE_DIR = Path(__file__).resolve().parent

# Database configuration
DATABASE_DIR = BASE_DIR / "data"
DATABASE_DIR.mkdir(exist_ok=True)
DATABASE_PATH = DATABASE_DIR / "vet_lab_spec.db"
DATABASE_URL = f"sqlite:///{DATABASE_PATH}"

# Optical resolution constraints
OPTICAL_RESOLUTION_MIN = 0.001  # OD
OPTICAL_RESOLUTION_MAX = 0.1  # OD

# Curve fitting
R_SQUARED_THRESHOLD = 0.995
MAX_PIECEWISE_SEGMENTS = 4
MIN_DATA_POINTS = 4

# Model recommendation preference order (fewer parameters preferred)
MODEL_PREFERENCE_ORDER = ["linear", "logarithmic", "quadratic"]

# Baseline computation
LOW_SLOPE_THRESHOLD = 0.001  # OD/unit - flag if minimum slope is below this
SIGNIFICANT_FIGURES = 4

# Species configuration
SUPPORTED_SPECIES = ["Dog", "Cat", "Horse", "Avian"]

# Comparison engine
MAX_COMPARISON_MODELS = 10
MIN_COMPARISON_MODELS = 2

# Literature validation
MIN_LITERATURE_SAMPLE_SIZE = 10
LITERATURE_OVERLAP_THRESHOLD = 0.50  # < 50% triggers Uncertainty_Note

# Species divergence flagging
SPECIES_DIVERGENCE_FACTOR = 3.0  # flag if range differs by this factor

# Reportable range multipliers
REPORTABLE_RANGE_LOW_MULTIPLIER = 0.5
REPORTABLE_RANGE_HIGH_MULTIPLIER = 2.0

# Export settings
EXPORT_FORMATS = ["csv", "pdf"]

# API settings
API_TITLE = "Vet Lab Spec Analyzer API"
API_VERSION = "1.0.0"
CORS_ORIGINS = ["http://localhost:5173"]  # Vite dev server default
