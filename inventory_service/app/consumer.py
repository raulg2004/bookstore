import json
import logging
import os
import threading
import time
from confluent_kafka import Consumer, TopicPartition
from sqlalchemy import select
from app import models
from app.database import SessionLocal

log = logging.getLogger("inventory.consumer")
BOOTSTRAP = os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
TOPIC = "order-events"

def handle_order_created(event: dict) -> None:
    with SessionLocal() as db:
        #later we'll replace it with an inbox table
        existing = db.scalar(select(models.Reservation).where(models.Reservation.order_id == event["order_id"]))
        if existing:
            log.info("Order %s already handled, skipping", event["order_id"])
            return

        book = db.get(models.Book, event["book_id"], with_for_update=True)
        if book is not None and book.available >= event["qty"]:
            book.reserved += event["qty"]
            status = "RESERVED"
        else:
            status = "FAILED"

        db.add(models.Reservation(order_id=event["order_id"], book_id=event["book_id"], qty=event["qty"], status=status,))
        db.commit()
        log.info("Order %s -> %s", event["order_id"], status)


def run_consumer(stop: threading.Event) -> None:
    consumer = Consumer({"bootstrap.servers":BOOTSTRAP, "group.id":"inventory-service", "auto.offset.reset":"earliest", "enable.auto.commit":False,})
    consumer.subscribe([TOPIC])
    try:
        while not stop.is_set():
            msg = consumer.poll(1.0)
            if msg is None:
                continue
            if msg.error():
                log.warning("Kafka: %s", msg.error())
                continue
            try:
                event = json.loads(msg.value())
                if event.get("type") == "OrderCreated":
                    handle_order_created(event)
                consumer.commit(message=msg, asynchronous=False)
            except Exception:
                log.exception("Could not handle message, retrying")
                consumer.seek(TopicPartition(msg.topic(), msg.partition(), msg.offset()))
                time.sleep(2)
    finally:
        consumer.close()