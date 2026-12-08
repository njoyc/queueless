"""Promote a previously registered account to staff or admin."""
import argparse
from app.db.database import SessionLocal
from app.db.models import User, UserRole


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("email")
    parser.add_argument("--role", choices=["staff", "admin"], default="staff")
    args = parser.parse_args()
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == args.email.lower()).first()
        if user is None:
            parser.error("No account with that email. Register it first.")
        user.role = UserRole(args.role)
        db.commit()
        print(f"{user.email} is now {args.role}.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
