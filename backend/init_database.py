"""Database initialization script.

Run this script to create all tables defined by the ORM models.
Usage: python -m backend.init_database
"""

from backend.models import init_db


def main():
    """Initialize the database by creating all tables."""
    print("Initializing database...")
    init_db()
    print("Database tables created successfully.")


if __name__ == "__main__":
    main()
