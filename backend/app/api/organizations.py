from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import Organization, User, UserRole
from app.schemas.organization import (
    OrganizationCreate,
    OrganizationResponse,
)
from app.core.dependencies import require_roles
router = APIRouter(prefix="/organizations", tags=["Organizations"])


@router.post(
    "/",
    response_model=OrganizationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_organization(
    organization: OrganizationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    new_organization = Organization(
        name=organization.name,
        description=organization.description,
    )

    db.add(new_organization)
    db.commit()
    db.refresh(new_organization)

    return new_organization

@router.get("/", response_model=list[OrganizationResponse])
def get_organizations(db: Session = Depends(get_db)):
    organizations = db.query(Organization).all()
    return organizations
