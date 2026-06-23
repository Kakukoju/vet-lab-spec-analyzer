"""AnalyteSpec ORM model for storing analyte specification data per analyzer."""

import enum

from sqlalchemy import Float, ForeignKey, Integer, String, Enum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.models.database import Base


class DataSource(str, enum.Enum):
    """Source type for analyte specification data."""
    MANUFACTURER = "manufacturer"
    LITERATURE = "literature"


class Species(str, enum.Enum):
    """Supported animal species."""
    DOG = "Dog"
    CAT = "Cat"
    HORSE = "Horse"
    AVIAN = "Avian"


class AnalyteSpec(Base):
    """Analyte specification record linked to an analyzer.

    Stores TAE, LoD, LoQ, reportable range, CV%, data source,
    and uncertainty notes for a specific analyte-species combination.
    """
    __tablename__ = "analyte_specs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    analyzer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("analyzer_specs.id"), nullable=False
    )
    analyte_name: Mapped[str] = mapped_column(String, nullable=False)
    species: Mapped[Species] = mapped_column(Enum(Species), nullable=False)
    tae_percent: Mapped[float] = mapped_column(Float, nullable=False)
    lod: Mapped[float] = mapped_column(Float, nullable=False)
    loq: Mapped[float | None] = mapped_column(Float, nullable=True)
    reportable_range_low: Mapped[float] = mapped_column(Float, nullable=False)
    reportable_range_high: Mapped[float] = mapped_column(Float, nullable=False)
    cv_percent: Mapped[float | None] = mapped_column(Float, nullable=True)
    data_source: Mapped[DataSource] = mapped_column(
        Enum(DataSource), nullable=False
    )
    uncertainty_note: Mapped[str | None] = mapped_column(String, nullable=True)

    # Relationship back to analyzer
    analyzer: Mapped["AnalyzerSpec"] = relationship(
        "AnalyzerSpec", back_populates="analyte_specs"
    )

    def __repr__(self) -> str:
        return (
            f"<AnalyteSpec(id={self.id}, analyte='{self.analyte_name}', "
            f"species='{self.species.value}', source='{self.data_source.value}')>"
        )
