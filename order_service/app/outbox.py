#here we do nnot send to Kafka directly, we save the message in the DB with the same transaction as the business change,
#and after a backround thread sends it later
#so in this way the message is never lost
import logging
import threading
import uuid
from datetime import datetime, timezone
from sqlalchemy import JSON, DateTime, String, func, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, Session, mapped_column
from app.database import Base, SessionLocal
from app.faults import faults
from app.kafka_client import publish

log = logging.getLogger("outbox")
POLL_SECONDS = 1.0
BATCH_SIZE = 50

class OutboxEvent(Base):
    """message waiting to be sent that is written in the same transaction as the business change"""
    __tablename__ = "outbox"
    id:Mapped[int] = mapped_column(primary_key=True)
    event_id:Mapped[str] = mapped_column(String(36), unique=True) #unique id of the message, lets receivers spot duplicates
    aggregate_id:Mapped[str] = mapped_column(String(50)) #the order id, also used as the Kafka key
    event_type:Mapped[str] = mapped_column(String(50))
    topic:Mapped[str] = mapped_column(String(100))
    payload:Mapped[dict] = mapped_column(JSON().with_variant(JSONB(), "postgresql"))
    created_at:Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    published_at:Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True) #NULL = not sent yet

def add_event(db: Session, topic: str, event_type: str, order_id: int, **data) -> None:
    """save a message in the outbox and the relay sends it after the commit, so this does not commit, the caller commits it together with its own changes"""
    event_id = str(uuid.uuid4())
    db.add(OutboxEvent(event_id=event_id, aggregate_id=str(order_id), event_type=event_type, topic=topic, payload={"event_id": event_id, "type": event_type, "order_id": order_id, **data}))

def publish_batch() -> int:
    """send up to BATCH_SIZE unpublished outbox rows to Kafka and returns how many were sent"""
    sent = 0
    with SessionLocal() as db:
        rows = db.scalars(select(OutboxEvent).where(OutboxEvent.published_at.is_(None)).order_by(OutboxEvent.id).limit(BATCH_SIZE).with_for_update(skip_locked=True)).all()  #two relays never grab the same row
        try:
            for row in rows:
                publish(row.topic, key=row.aggregate_id, payload=row.payload)
                if faults.duplicate_publish:
                    #simulates relay crashed after sending, before marking, the same message arrives twice
                    publish(row.topic, key=row.aggregate_id, payload=row.payload)
                row.published_at = datetime.now(timezone.utc)
                sent += 1
        finally:
            db.commit()  #marks as published only the rows that were really sent
    return sent

def relay_loop(stop: threading.Event) -> None:
    """the backround thread, keeps sending outbox rows until stop is set"""
    while not stop.is_set():
        sent = 0
        try:
            sent = publish_batch()
            if sent:
                log.info("Relay published %s event(s)", sent)
        except Exception as exc:
            log.warning("Relay could not publish, will retry: %s", exc)
        if sent == 0:  #only sleep when there was nothing to send
            stop.wait(POLL_SECONDS)