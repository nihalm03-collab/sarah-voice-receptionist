"""Add conversation_id (link to the call) to appointment_requests. Safe to run more than once.

Run from the repo root, after backing up sarah.db:
    python -m scripts.add_conversation_link
"""
from sqlalchemy import inspect, text

from app.database.connection import engine as default_engine

INDEX = "ix_appointment_requests_conversation_id"


def migrate(engine) -> None:
    insp = inspect(engine)
    if "appointment_requests" not in insp.get_table_names():
        print("No appointment_requests table yet. Nothing to do (create_all will make it).")
        return

    has_column = "conversation_id" in {
        c["name"] for c in insp.get_columns("appointment_requests")
    }

    with engine.begin() as conn:
        if not has_column:
            conn.execute(text(
                "ALTER TABLE appointment_requests ADD COLUMN conversation_id "
                "INTEGER REFERENCES conversations(id) ON DELETE SET NULL"
            ))
        conn.execute(text(
            f"CREATE INDEX IF NOT EXISTS {INDEX} ON appointment_requests (conversation_id)"
        ))

    if has_column:
        print("conversation_id already exists. Nothing to do.")
    else:
        print("Added conversation_id. Existing requests are not linked to a call (NULL).")


if __name__ == "__main__":
    migrate(default_engine)
