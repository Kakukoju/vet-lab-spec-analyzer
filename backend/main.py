"""Main entry point for the Vet Lab Spec Analyzer backend.

Run with: uvicorn backend.main:app --reload
"""

from backend.api.routes import app  # noqa: F401

__all__ = ["app"]
