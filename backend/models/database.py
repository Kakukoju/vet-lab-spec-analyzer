"""Database engine, session, and Base configuration for SQLAlchemy ORM."""

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from backend.config import DATABASE_URL


engine = create_engine(DATABASE_URL, echo=False)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    """Declarative base class for all ORM models."""
    pass


def get_session():
    """Create a new database session. Use as a context manager or close manually."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def init_db():
    """Create all tables defined by ORM models."""
    from backend.models import AnalyzerSpec, AnalyteSpec, SpeciesReference, LiteratureEntry  # noqa: F401
    Base.metadata.create_all(bind=engine)
