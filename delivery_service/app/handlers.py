from sqlalchemy.orm import Session
from app import models
from app.faults import faults
from app.models import DeliveryStatus
from app.outbox import add_event

GROUP = "delivery-service"
TOPICS = ["delivery-commands"]  #commands addressed to us
EVENTS = "delivery-events"      #where we send our answers

def create_delivery(db: Session, cmd: dict) -> None:
    """T3: the last step of the saga, so it needs no compensation of its own"""
    failed = faults.fail_deliveries  #stands in for "no courier available"
    db.add(models.Delivery( #saved even when it failed, so we keep a record
        order_id=cmd["order_id"],
        status=DeliveryStatus.FAILED if failed else DeliveryStatus.SCHEDULED,
    ))
    if failed:
        add_event(db, EVENTS, "DeliveryFailed", cmd["order_id"], reason="no courier available, sorry its cigarette break")
    else:
        add_event(db, EVENTS, "DeliveryCreated", cmd["order_id"])

HANDLERS = {
    "CreateDelivery": create_delivery,
}