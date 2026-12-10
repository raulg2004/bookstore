from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.database import get_db
from app.faults import faults
from app.outbox import OutboxEvent
from app.inbox import ProcessedMessage
from app import locks
from app import consumer

router = APIRouter(prefix="/admin", tags=["admin"]) #debug endpoints, not part of the real bookstore API

@router.get("/outbox")
def list_outbox(db: Session = Depends(get_db)):
    """lists every outbox message and whether it was already sent"""
    rows = db.scalars(select(OutboxEvent).order_by(OutboxEvent.id)).all()
    return [
            {"id":r.id, "type":r.event_type, "topic":r.topic, "order_id":r.aggregate_id, "event_id":r.event_id, "created_at":r.created_at, "published_at":r.published_at}
            for r in rows
        ]

@router.get("/inbox")
def list_inbox(db: Session = Depends(get_db)):
    rows = db.scalars(select(ProcessedMessage).order_by(ProcessedMessage.processed_at)).all()
    return {
        "processed_count": len(rows),
        "duplicates_skipped": consumer.duplicates_skipped,
        "messages": [{"message_id": r.message_id, "processed_at": r.processed_at} for r in rows],
    }

@router.get("/faults")
def get_faults():
    return faults.as_dict()

@router.put("/faults")
def set_faults(changes: dict[str, bool]):
    """turn faults on or off, like {"fail_payments": true}"""
    unknown = [name for name in changes if name not in faults.as_dict()] #reject names that are not real switches
    if unknown:
        raise HTTPException(status_code=400, detail=f"unknown fault(s): {unknown}")
    for name, value in changes.items():
        setattr(faults, name, value)
    return faults.as_dict()

@router.get("/locks")
def list_locks():
    """the semantic locks currently held in Redis"""
    try:
        return locks.list_locks()
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Redis unavailable: {exc}")