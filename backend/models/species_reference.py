"""SpeciesReference ORM model for storing species-specific reference intervals."""

from typing import Optional

from sqlalchemy import Boolean, Float, Integer, String, Enum
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.database import Base
from backend.models.analyte_spec import Species


class SpeciesReference(Base):
    """Species-specific reference interval and clinical range data.

    Stores reference intervals, cutoff values, and clinical ranges
    for each analyte-species combination. Flags combinations that
    require species-specific calibration.
    """
    __tablename__ = "species_references"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    analyte_name: Mapped[str] = mapped_column(String, nullable=False)
    species: Mapped[Species] = mapped_column(Enum(Species), nullable=False)
    reference_interval_low: Mapped[float] = mapped_column(Float, nullable=False)
    reference_interval_high: Mapped[float] = mapped_column(Float, nullable=False)
    cutoff_value: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    clinical_range_low: Mapped[float] = mapped_column(Float, nullable=False)
    clinical_range_high: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String, nullable=False)
    requires_species_specific_cal: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    clinical_tea_goal: Mapped[Optional[float]] = mapped_column(
        Float, nullable=True, default=None,
        comment="Clinical TEa goal (%) from ASVCP guidelines or biological variation data"
    )
    tea_source: Mapped[Optional[str]] = mapped_column(
        String, nullable=True, default=None,
        comment="Source of TEa goal: ASVCP, biological_variation, or clinical_decision"
    )
    optimal_wavelength_nm: Mapped[Optional[float]] = mapped_column(
        Float, nullable=True, default=None,
        comment="Optimal measurement wavelength in nm for this analyte method"
    )

    def __repr__(self) -> str:
        return (
            f"<SpeciesReference(id={self.id}, analyte='{self.analyte_name}', "
            f"species='{self.species.value}', "
            f"range=[{self.reference_interval_low}-{self.reference_interval_high}])>"
        )
