import json
import logging
import os
import threading
import time
from collections.abc import Callable
from confluent_kafka import Consumer, TopicPartition
from sqlalchemy.orm import Session
from app.database import SessionLocal

log = logging.getLogger("consumer")
BOOTSTRAP = os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
Handler = Callable[[Session, dict], None]

def process_message(event: dict, handlers: dict[str, Handler]) -> None:
    """run the handler for this message type inside ONE database transaction."""
    handler = handlers.get(event.get("type"))
    if handler is None:
        return  #a message type this service does not care about
    with SessionLocal() as db:
        handler(db, event)
        db.commit()

def run_consumer(stop: threading.Event, group_id: str, topics: list[str], handlers: dict[str, Handler]) -> None:
    consumer = Consumer({"bootstrap.servers": BOOTSTRAP, "group.id": group_id, "auto.offset.reset": "earliest", "enable.auto.commit": False, "allow.auto.create.topics": True, "topic.metadata.refresh.interval.ms": 10000,})
    consumer.subscribe(topics)
    try:
        while not stop.is_set():
            msg = consumer.poll(1.0)
            if msg is None:
                continue
            if msg.error():
                log.warning("Kafka: %s", msg.error())
                continue
            try:
                process_message(json.loads(msg.value()), handlers)
                #telling Kafka we are done only after our database transaction committed
                consumer.commit(message=msg, asynchronous=False)
            except Exception:
                log.exception("Could not handle message, retrying")
                consumer.seek(TopicPartition(msg.topic(), msg.partition(), msg.offset()))
                time.sleep(2)
    finally:
        consumer.close()
