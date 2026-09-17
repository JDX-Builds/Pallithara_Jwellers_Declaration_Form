from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

from app.core.config import settings

DATABASE_URL = f"sqlite:///{settings.database_path}"

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False}
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db():
    """
    Used by FastAPI routes to get a database session per-request,
    and automatically close it when the request is done —
    even if an error occurs mid-request.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()