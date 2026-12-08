from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.database import get_db
from app.faults import faults
from app.outbox import OutboxEvent

router = APIRouter(prefix="/admin", tags=["admin"])

@router.get("/outbox")
def list_outbox(db: Session = Depends(get_db)):
    rows = db.scalars(select(OutboxEvent).order_by(OutboxEvent.id)).all()
    return [
            {"id":r.id, "type":r.event_type, "topic":r.topic, "order_id":r.aggregate_id, "event_id":r.event_id, "created_at":r.created_at, "published_at":r.published_at}
            for r in rows
        ]

@router.get("/faults")
def get_faults():
    return faults.as_dict()

@router.put("/faults")
def set_faults(changes: dict[str, bool]):
    unknown = [name for name in changes if name not in faults.as_dict()]
    if unknown:
        raise HTTPException(status_code=400, detail=f"unknown fault(s): {unknown}")
    for name, value in changes.items():
        setattr(faults, name, value)
    return faults.as_dict()