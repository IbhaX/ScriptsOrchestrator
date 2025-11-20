"""Database session management.

Provides a SQLAlchemy engine, session factory, and dependency for FastAPI.
"""
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.config import settings

engine = create_engine(settings.DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> SessionLocal:
    """FastAPI dependency to get a database session.

    Yields:
        SessionLocal: SQLAlchemy session bound to the engine.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
