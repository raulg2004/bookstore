import logging
import threading
from datetime import datetime, timezone
from sqlalchemy import select
from app.database import SessionLocal
from app.kafka_client import publish
from app.models import OutboxEvent

log = logging.getLogger("order.outbox")
POLL_SECONDS = 1.0
BATCH_SIZE = 50

def publish_batch() -> int:
    """send up to BATCH_SIZE unpublished outbox rows to Kafka it returns how many were sent"""
    sent = 0
    with SessionLocal() as db:
        rows = db.scalars(select(OutboxEvent).where(OutboxEvent.published_at.is_(None)).order_by(OutboxEvent.id).limit(BATCH_SIZE).with_for_update(skip_locked=True)).all()  #two relays never grab the same row
        try:
            for row in rows:
                publish(row.topic, key=row.aggregate_id, payload=row.payload)
                row.published_at = datetime.now(timezone.utc)
                sent += 1
        finally:
            db.commit()  #marks as published only the rows that were really sent
    return sent


def relay_loop(stop: threading.Event) -> None:
    while not stop.is_set():
        sent = 0
        try:
            sent = publish_batch()
            if sent:
                log.info("Relay published %s event(s)", sent)
        except Exception as exc:
            log.warning("Relay could not publish, will retry: %s", exc)
        if sent == 0:
            stop.wait(POLL_SECONDS)