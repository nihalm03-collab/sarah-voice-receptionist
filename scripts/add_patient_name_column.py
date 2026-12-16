from sqlalchemy import inspect, text

from app.database.connection import engine


def main():
    columns = [
        c["name"] for c in inspect(engine).get_columns("appointment_requests")
    ]

    if "patient_name" in columns:
        print("patient_name already exists. Nothing to do.")
        return

    with engine.begin() as conn:
        conn.execute(
            text("ALTER TABLE appointment_requests ADD COLUMN patient_name VARCHAR")
        )
        # Existing rows keep the name they show today.
        conn.execute(
            text(
                "UPDATE appointment_requests SET patient_name = ("
                "SELECT name FROM patients "
                "WHERE patients.id = appointment_requests.patient_id) "
                "WHERE patient_name IS NULL"
            )
        )
        count = conn.execute(
            text("SELECT COUNT(*) FROM appointment_requests")
        ).scalar()

    print(f"Added patient_name and filled {count} existing rows.")


if __name__ == "__main__":
    main()