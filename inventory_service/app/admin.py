from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.database import get_db
from app.faults import faults
from app.outbox import OutboxEvent
from app.inbox import ProcessedMessage
from pydantic import BaseModel, Field
from app.models import Book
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

class AvailableIn(BaseModel):
    available: int = Field(ge=0)

@router.put("/books/{book_id}/available")
def set_available(book_id: int, body: AvailableIn, db: Session = Depends(get_db)):
    """make exactly 'available' copies free (stock = reserved + available) this is for the demo"""
    book = db.get(Book, book_id, with_for_update=True)
    if book is None:
        raise HTTPException(status_code=404, detail="Book not found")
    book.stock = book.reserved + body.available
    db.commit()
    return {"book_id": book.book_id, "stock": book.stock, "reserved": book.reserved, "available": book.available}