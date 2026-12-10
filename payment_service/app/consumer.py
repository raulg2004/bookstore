import json
import logging
import os
import threading
import time
from collections.abc import Callable
from confluent_kafka import Consumer, TopicPartition
from sqlalchemy.orm import Session
from app.database import SessionLocal
from app.inbox import claim

log = logging.getLogger("consumer")
BOOTSTRAP = os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
Handler = Callable[[Session, dict], None] #the hanndler receives the DB sesion and the event as a dict
duplicates_skipped = 0  #in-memory, resets on restart, only for the dashboard

def process_message(event: dict, handlers: dict[str, Handler]) -> None:
    """run the handler for this message type inside ONE database transaction"""
    global duplicates_skipped
    handler = handlers.get(event.get("type"))
    if handler is None:
        return  #a message type this service does not care about
    with SessionLocal() as db:
        if not claim(db, event["event_id"]):
            log.info("Duplicate %s (%s) skipped", event["type"], event["event_id"])
            duplicates_skipped += 1  
            return  #do nothing, but still acknowledge it to Kafka
        handler(db, event)
        db.commit()  #the work and the inbox record become permanent together
        

def run_consumer(stop: threading.Event, group_id: str, topics: list[str], handlers: dict[str, Handler]) -> None:
    """reads the messages from Kafka in a loop and sends them to their handler"""
    #group.id = one group per service, so each service gets every message once
    #auto.offset.rest=earliest so that a new group starts reading from the beginning
    #enable.auto.commit=False to tell Kafka that we are "done" after the DB commit
    consumer = Consumer({"bootstrap.servers": BOOTSTRAP, "group.id": group_id, "auto.offset.reset": "earliest", "enable.auto.commit": False, "allow.auto.create.topics": True, "topic.metadata.refresh.interval.ms": 10000})
    consumer.subscribe(topics)
    try:
        while not stop.is_set():
            msg = consumer.poll(1.0) #wait up to 1 second for a message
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
                consumer.seek(TopicPartition(msg.topic(), msg.partition(), msg.offset())) #go back to the same message so it is read again (at-least-once)
                time.sleep(2) #short pause so we don't retry in a tight loop
    finally:
        consumer.close()
