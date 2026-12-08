from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session
from fastapi import WebSocket, WebSocketDisconnect
from jose import JWTError, jwt
from app.core.config import settings
from app.core.security import ALGORITHM

from app.core.websocket_manager import manager
from app.core.dependencies import (
    get_current_user,
    require_organization_access,
    require_roles,
)
from app.db.database import get_db, SessionLocal
from app.db.models import (
    QueueEntry,
    QueueStatus,
    Service,
    User,
    UserRole,
)
from app.schemas.queue import (
    QueueEntryResponse,
    QueueJoinRequest,
    QueueStatusResponse,
)


router = APIRouter(
    prefix="/queue",
    tags=["Queue"],
)

async def broadcast_queue_state(
    service_id: int,
    db: Session,
):
    waiting_count = (
        db.query(QueueEntry)
        .filter(
            QueueEntry.service_id == service_id,
            QueueEntry.status == QueueStatus.WAITING,
        )
        .count()
    )

    current_entry = (
        db.query(QueueEntry)
        .filter(
            QueueEntry.service_id == service_id,
            QueueEntry.status == QueueStatus.SERVING,
        )
        .first()
    )

    await manager.broadcast(
        service_id,
        {
            "event": "queue_updated",
            "service_id": service_id,
            "waiting_count": waiting_count,
            "current_token": (
                current_entry.token_number
                if current_entry
                else None
            ),
        },
    )


@router.post(
    "/join",
    response_model=QueueEntryResponse,
    status_code=status.HTTP_201_CREATED,
)
async def join_queue(
    request: QueueJoinRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(UserRole.CUSTOMER)
    ),
):
    service = db.query(Service).filter(Service.id == request.service_id).with_for_update().first()

    if not service or not service.active:
        raise HTTPException(
            status_code=404,
            detail="Service not found",
        )

    existing_entry = (
        db.query(QueueEntry)
        .filter(
            QueueEntry.service_id == request.service_id,
            QueueEntry.user_id == current_user.id,
            QueueEntry.status.in_(
                [QueueStatus.WAITING, QueueStatus.SERVING]
            ),
        )
        .first()
    )

    if existing_entry:
        raise HTTPException(
            status_code=400,
            detail="You are already in this queue",
        )

    last_token = (
        db.query(func.max(QueueEntry.token_number))
        .filter(QueueEntry.service_id == service.id)
        .scalar()
    )

    next_token = (last_token or 0) + 1

    entry = QueueEntry(
        service_id=service.id,
        user_id=current_user.id,
        token_number=next_token,
    )

    db.add(entry)
    db.commit()
    db.refresh(entry)

    await broadcast_queue_state(service.id, db)

    return entry

@router.get("/{service_id}/status", response_model=QueueStatusResponse)
def get_queue_status(
    service_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service = db.get(Service, service_id)
    if not service:
        raise HTTPException(status_code=404, detail="Service not found")
    if current_user.role == UserRole.STAFF:
        require_organization_access(current_user, service.organization_id)

    waiting_count = (
        db.query(QueueEntry)
        .filter(
            QueueEntry.service_id == service_id,
            QueueEntry.status == QueueStatus.WAITING,
        )
        .count()
    )

    serving_entry = (
        db.query(QueueEntry)
        .filter(
            QueueEntry.service_id == service_id,
            QueueEntry.status == QueueStatus.SERVING,
        )
        .first()
    )

    my_entry = (
        db.query(QueueEntry)
        .filter(
            QueueEntry.service_id == service_id,
            QueueEntry.user_id == current_user.id,
            QueueEntry.status.in_(
                [QueueStatus.WAITING, QueueStatus.SERVING]
            ),
        )
        .first()
    )

    my_position = None

    if my_entry and my_entry.status == QueueStatus.WAITING:
        people_ahead = (
            db.query(QueueEntry)
            .filter(
                QueueEntry.service_id == service_id,
                QueueEntry.status == QueueStatus.WAITING,
                QueueEntry.token_number < my_entry.token_number,
            )
            .count()
        )
        my_position = people_ahead + 1

    return QueueStatusResponse(
        service_id=service_id,
        waiting_count=waiting_count,
        current_token=(
            serving_entry.token_number
            if serving_entry
            else None
        ),
        current_entry_id=(
            serving_entry.id
            if serving_entry
            else None
        ),
        my_token=(
            my_entry.token_number
            if my_entry
            else None
        ),
        my_position=my_position,
    )


@router.post(
    "/{service_id}/next",
    response_model=QueueEntryResponse,
)
async def call_next(
    service_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(UserRole.STAFF, UserRole.ADMIN)
    ),
):
    service = db.query(Service).filter(Service.id == service_id).with_for_update().first()
    if not service:
        raise HTTPException(status_code=404, detail="Service not found")
    require_organization_access(current_user, service.organization_id)

    current_serving = (
        db.query(QueueEntry)
        .filter(
            QueueEntry.service_id == service_id,
            QueueEntry.status == QueueStatus.SERVING,
        )
        .first()
    )

    if current_serving:
        raise HTTPException(
            status_code=400,
            detail="A customer is already being served",
        )

    next_entry = (
        db.query(QueueEntry)
        .filter(
            QueueEntry.service_id == service_id,
            QueueEntry.status == QueueStatus.WAITING,
        )
        .order_by(QueueEntry.joined_at)
        .with_for_update()
        .first()
    )

    if not next_entry:
        raise HTTPException(
            status_code=404,
            detail="Queue is empty",
        )

    next_entry.status = QueueStatus.SERVING
    next_entry.called_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(next_entry)

    await broadcast_queue_state(service_id, db)

    return next_entry


@router.post(
    "/entry/{entry_id}/complete",
    response_model=QueueEntryResponse,
)
async def complete_entry(
    entry_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(UserRole.STAFF, UserRole.ADMIN)
    ),
):
    entry = (
        db.query(QueueEntry)
        .filter(QueueEntry.id == entry_id)
        .with_for_update()
        .first()
    )

    if not entry:
        raise HTTPException(
            status_code=404,
            detail="Queue entry not found",
        )

    service = db.get(Service, entry.service_id)
    if not service:
        raise HTTPException(status_code=404, detail="Service not found")
    require_organization_access(current_user, service.organization_id)

    if entry.status != QueueStatus.SERVING:
        raise HTTPException(
            status_code=400,
            detail="Customer is not currently being served",
        )

    entry.status = QueueStatus.COMPLETED
    entry.completed_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(entry)

    service_id = entry.service_id

    await broadcast_queue_state(service_id, db)

    return entry

@router.websocket("/{service_id}/ws")
async def queue_websocket(
    websocket: WebSocket,
    service_id: int,
):
    protocols = websocket.headers.get("sec-websocket-protocol", "").split(",")
    token = next((item.strip()[7:] for item in protocols if item.strip().startswith("bearer.")), None)
    if not token:
        await websocket.close(code=1008)
        return
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])
        user_id = int(payload.get("sub", ""))
        db_user = SessionLocal()
        try:
            user = db_user.get(User, user_id)
            service = db_user.get(Service, service_id)
            allowed = user is not None and service is not None and (
                user.role == UserRole.ADMIN
                or (user.role == UserRole.STAFF and user.organization_id == service.organization_id)
                or (user.role == UserRole.CUSTOMER and db_user.query(QueueEntry).filter(
                    QueueEntry.service_id == service_id,
                    QueueEntry.user_id == user_id,
                    QueueEntry.status.in_([QueueStatus.WAITING, QueueStatus.SERVING]),
                ).first() is not None)
            )
            if not allowed:
                await websocket.close(code=1008)
                return
        finally:
            db_user.close()
    except (JWTError, ValueError, TypeError):
        await websocket.close(code=1008)
        return
    await manager.connect(service_id, websocket)

    try:
        while True:
            await websocket.receive_text()

    except WebSocketDisconnect:
        manager.disconnect(service_id, websocket)
