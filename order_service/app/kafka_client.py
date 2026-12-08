import json
import os
from confluent_kafka import Producer

BOOTSTRAP = os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
_producer = Producer({"bootstrap.servers": BOOTSTRAP, "acks": "all", "message.timeout.ms": 5000,}) #stops after 5sec, it will nnot try forever
#acks=all so the broker confirms only after the message is safely stored

def publish(topic: str, key: str, payload: dict) -> None:
    """send one JSON message to Kafka and wait until the broker confirms it"""
    errors = []

    def on_delivery(err, msg): #Kafka calls this once per message and we have the error if sending failed
        if err is not None:
            errors.append(err)

    # messages with the same key always go to the same partition, so they stay in order
    _producer.produce(topic, key=key, value=json.dumps(payload), on_delivery=on_delivery)
    remaining = _producer.flush(10) #wait up to 10s and returns how many messages are still not sent
    if remaining or errors:
        raise RuntimeError(f"Kafka delivery failed: {errors[0] if errors else 'timeout'}")