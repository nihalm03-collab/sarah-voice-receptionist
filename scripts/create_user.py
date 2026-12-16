import getpass

from app.core.security import hash_password
from app.database.connection import SessionLocal, create_tables
from app.models.user import User


def main():
    create_tables()

    email = input("Email: ").strip().lower()
    role = input("Role (owner/staff) [owner]: ").strip() or "owner"
    if role not in ("owner", "staff"):
        print("Role must be owner or staff.")
        return

    password = getpass.getpass("Password (at least 12 characters): ")
    if len(password) < 12:
        print("Password is too short.")
        return
    if password != getpass.getpass("Repeat password: "):
        print("Passwords do not match.")
        return

    db = SessionLocal()
    try:
        if db.query(User).filter(User.email == email).first():
            print("A user with this email already exists.")
            return
        db.add(User(email=email, password_hash=hash_password(password), role=role))
        db.commit()
        print(f"Created {role}: {email}")
    finally:
        db.close()


if __name__ == "__main__":
    main()