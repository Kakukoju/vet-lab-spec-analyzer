"""AnalyzerSpec ORM model for storing analyzer specification records."""

import enum
from datetime import date

from sqlalchemy import Date, Enum, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.models.database import Base


class AnalyzerCategory(str, enum.Enum):
    """Supported analyzer categories."""
    BIOCHEMISTRY = "biochemistry"
    IMMUNOLOGY = "immunology"
    HEMATOLOGY = "hematology"


class AnalyzerSpec(Base):
    """Analyzer specification record.

    Stores manufacturer analyzer data including optical specifications
    and publication metadata.
    """
    __tablename__ = "analyzer_specs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    manufacturer: Mapped[str] = mapped_column(String(100), nullable=False)
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    category: Mapped[AnalyzerCategory] = mapped_column(
        Enum(AnalyzerCategory), nullable=False
    )
    wavelength_nm: Mapped[float] = mapped_column(Float, nullable=False)
    resolution_od: Mapped[float] = mapped_column(Float, nullable=False)
    path_length_mm: Mapped[float] = mapped_column(Float, nullable=False)
    publication_date: Mapped[date] = mapped_column(Date, nullable=False)

    # Relationship to analyte specs
    analyte_specs: Mapped[list["AnalyteSpec"]] = relationship(
        "AnalyteSpec", back_populates="analyzer", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return (
            f"<AnalyzerSpec(id={self.id}, manufacturer='{self.manufacturer}', "
            f"model='{self.model_name}', category='{self.category.value}')>"
        )
