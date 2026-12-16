from sqlalchemy import inspect, text

from app.database.connection import engine


def main():
    columns = [
        c["name"] for c in inspect(engine).get_columns("appointment_requests")
    ]

    if "doctor" in columns:
        print("doctor already exists. Nothing to do.")
        return

    with engine.begin() as conn:
        conn.execute(
            text("ALTER TABLE appointment_requests ADD COLUMN doctor VARCHAR")
        )

    print("Added doctor column. Existing rows have no doctor.")


if __name__ == "__main__":
    main()