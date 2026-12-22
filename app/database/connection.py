
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, DeclarativeBase, Session
from typing import Generator

# Database location
DATABASE_URL = "sqlite:///./sarah.db"

# Create database engine
engine = create_engine(
    DATABASE_URL,
    connect_args={
        "check_same_thread": False,
        "timeout": 30
    },
    # Database errors must not quote names, phone numbers or caller speech in the logs.
    hide_parameters=True,
)

# Configure SQLite connections
@event.listens_for(engine, "connect")
def configure_sqlite(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()

    # Wait up to 30 seconds for database locks
    cursor.execute("PRAGMA busy_timeout=30000")

    # Allow readers while a write is in progress
    cursor.execute("PRAGMA journal_mode=WAL")

    # Enforce foreign keys (SQLite leaves them off by default). Only rows that are
    # written from now on are checked; run scripts/check_foreign_keys.py for old ones.
    cursor.execute("PRAGMA foreign_keys=ON")

    cursor.close()


# Create database sessions
SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False
)

# Base class for database models
class Base(DeclarativeBase):
    pass


def create_tables():
    Base.metadata.create_all(bind=engine)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()
