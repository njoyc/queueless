"""Idempotently create a small demo organization and service catalogue."""
from app.db.database import SessionLocal
from app.db.models import Organization, Service


def main():
    db = SessionLocal()
    try:
        organization = db.query(Organization).filter(Organization.name == "QueueLess Demo Clinic").first()
        if organization is None:
            organization = Organization(name="QueueLess Demo Clinic", description="Sample services for the QueueLess showcase.")
            db.add(organization)
            db.flush()
        catalogue = [
            ("General Consultation", "Meet with a care professional.", 30, 500),
            ("Dental Cleaning", "Routine dental cleaning and checkup.", 45, 800),
            ("Vaccination", "Walk-in vaccination service.", 15, 250),
        ]
        for name, description, duration, price in catalogue:
            exists = db.query(Service).filter(Service.organization_id == organization.id, Service.name == name).first()
            if exists is None:
                db.add(Service(organization_id=organization.id, name=name, description=description, duration_minutes=duration, price=price))
        db.commit()
        print(f"Demo data ready: {organization.name}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
