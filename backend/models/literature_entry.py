"""LiteratureEntry ORM model for storing peer-reviewed literature data."""

from sqlalchemy import Float, Integer, String, JSON, Enum, CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.database import Base
from backend.models.analyte_spec import Species


class LiteratureEntry(Base):
    """Literature-sourced data entry from peer-reviewed publications.

    Stores citation details, measured values, sample demographics,
    and methodology metadata. Sample size must be at least 10 subjects.
    """
    __tablename__ = "literature_entries"

    __table_args__ = (
        CheckConstraint("sample_size >= 10", name="ck_min_sample_size"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    analyte_name: Mapped[str] = mapped_column(String, nullable=False)
    species: Mapped[Species] = mapped_column(Enum(Species), nullable=False)
    measured_value_low: Mapped[float | None] = mapped_column(Float, nullable=True)
    measured_value_high: Mapped[float | None] = mapped_column(Float, nullable=True)
    unit: Mapped[str] = mapped_column(String, nullable=False)

    # Citation fields
    authors: Mapped[str] = mapped_column(String, nullable=False)
    title: Mapped[str] = mapped_column(String, nullable=False)
    journal: Mapped[str] = mapped_column(String, nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    volume: Mapped[str | None] = mapped_column(String, nullable=True)
    pages: Mapped[str | None] = mapped_column(String, nullable=True)
    doi: Mapped[str | None] = mapped_column(String, nullable=True)

    # Sample demographics
    sample_size: Mapped[int] = mapped_column(Integer, nullable=False)
    breed_composition: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    age_range_min: Mapped[float] = mapped_column(Float, nullable=False)
    age_range_max: Mapped[float] = mapped_column(Float, nullable=False)
    age_unit: Mapped[str] = mapped_column(String, nullable=False)
    sex_distribution: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    # Source type indicator
    source_type: Mapped[str] = mapped_column(
        String, nullable=False, default="literature"
    )

    def __repr__(self) -> str:
        return (
            f"<LiteratureEntry(id={self.id}, analyte='{self.analyte_name}', "
            f"species='{self.species.value}', "
            f"citation='{self.authors} ({self.year})')>"
        )
