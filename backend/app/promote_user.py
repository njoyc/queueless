"""Promote a previously registered account to staff or admin."""
import argparse
from app.db.database import SessionLocal
from app.db.models import Organization, User, UserRole


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("email")
    parser.add_argument("--role", choices=["staff", "admin"], default="staff")
    parser.add_argument("--organization-id", type=int)
    args = parser.parse_args()
    if args.role == "staff" and args.organization_id is None:
        parser.error("--organization-id is required when assigning the staff role")
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == args.email.lower()).first()
        if user is None:
            parser.error(
                "No account with that email in the configured database. "
                "Confirm this command and the running app use the same DATABASE_URL."
            )
        organization = None
        if args.role == "staff":
            organization = db.get(Organization, args.organization_id)
            if organization is None:
                parser.error(f"Organization {args.organization_id} does not exist")
        user.role = UserRole(args.role)
        user.organization_id = organization.id if organization else None
        db.commit()
        if organization:
            print(f"{user.email} is now staff for {organization.name} (id {organization.id}).")
        else:
            print(f"{user.email} is now admin.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
