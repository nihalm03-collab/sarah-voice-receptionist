from app.database.connection import SessionLocal
from app.models.patient import Patient
from app.models.appointment_request import AppointmentRequest

db = SessionLocal()

try:
    patient = (
        db.query(Patient)
        .filter(Patient.phone == "9876500001")
        .first()
    )

    if patient:
        db.query(AppointmentRequest).filter(
            AppointmentRequest.patient_id == patient.id
        ).delete()

        db.delete(patient)
        db.commit()

        print("Test patient and appointment requests deleted.")
    else:
        print("Test patient not found. Nothing to delete.")

except Exception:
    db.rollback()
    raise

finally:
    db.close()