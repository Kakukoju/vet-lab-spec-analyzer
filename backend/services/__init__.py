"""Services package for the Vet Lab Spec Analyzer.

Exports service modules for species reference data, analyzer specs,
literature entries, and computation engines.
"""

from backend.services.spec_catalog import (
    # Task 2.1 - Species Reference
    SpeciesReferenceResult,
    UnavailableReference,
    get_species_reference,
    list_analytes_by_species,
    compute_species_specific_calibration_flag,
    update_calibration_flags,
    # Task 2.2 - Analyzer Specifications
    add_analyzer_spec,
    get_analyzer_specs,
    get_supported_manufacturers,
    ValidationError,
    SUPPORTED_MANUFACTURERS,
    # Task 2.3 - Literature Entries
    DuplicateEntryError,
    add_literature_entry,
)

__all__ = [
    # Task 2.1
    "SpeciesReferenceResult",
    "UnavailableReference",
    "get_species_reference",
    "list_analytes_by_species",
    "compute_species_specific_calibration_flag",
    "update_calibration_flags",
    # Task 2.2
    "add_analyzer_spec",
    "get_analyzer_specs",
    "get_supported_manufacturers",
    "ValidationError",
    "SUPPORTED_MANUFACTURERS",
    # Task 2.3
    "DuplicateEntryError",
    "add_literature_entry",
]
