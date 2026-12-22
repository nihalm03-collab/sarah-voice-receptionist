"""Add updated_at and updated_by to appointment_requests. Safe to run more than once.

Run from the repo root, after backing up sarah.db:
    python -m scripts.add_status_columns
"""
from sqlalchemy import inspect, text

from app.database.connection import engine as default_engine

COLUMNS = {
    "updated_at": "DATETIME",
    "updated_by": "INTEGER REFERENCES users(id)",
}


def migrate(engine) -> None:
    if "appointment_requests" not in inspect(engine).get_table_names():
        print("No appointment_requests table yet. Nothing to do (create_all will make it).")
        return

    existing = {c["name"] for c in inspect(engine).get_columns("appointment_requests")}
    missing = [name for name in COLUMNS if name not in existing]
    if not missing:
        print("updated_at and updated_by already exist. Nothing to do.")
        return

    with engine.begin() as conn:
        for name in missing:
            conn.execute(
                text(f"ALTER TABLE appointment_requests ADD COLUMN {name} {COLUMNS[name]}")
            )
    print(f"Added: {', '.join(missing)}. Existing rows keep NULL.")


if __name__ == "__main__":
    migrate(default_engine)
