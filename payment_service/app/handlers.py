from sqlalchemy import select
from sqlalchemy.orm import Session
from app import models
from app.faults import faults
from app.models import PaymentStatus
from app.outbox import add_event

GROUP = "payment-service"
TOPICS = ["payment-commands"]  #commands addressed to us
EVENTS = "payment-events"      #where we send our answers

def charge_payment(db: Session, cmd: dict) -> None:
    """T2: charge the customer"""
    declined = faults.fail_payments  #stands in for "card declined" / "insufficient funds"
    db.add(models.Payment( #saved even when it failed, so we keep a record
        order_id=cmd["order_id"],
        amount_cents=cmd["amount_cents"],
        status=PaymentStatus.FAILED if declined else PaymentStatus.CHARGED,
    ))
    if declined:
        add_event(db, EVENTS, "PaymentFailed", cmd["order_id"], reason="card declined, not dinero")
    else:
        add_event(db, EVENTS, "PaymentCharged", cmd["order_id"])

def refund_payment(db: Session, cmd: dict) -> None:
    """C2: the compensation of charge_payment"""
    payment = db.scalar(select(models.Payment).where(models.Payment.order_id == cmd["order_id"]))
    if payment is not None and payment.status == PaymentStatus.CHARGED: #only undo if it really happened, so running it twice is safe
        payment.status = PaymentStatus.REFUNDED
    add_event(db, EVENTS, "PaymentRefunded", cmd["order_id"]) #always answer, so the saga can finish even if there was nothing to undo

HANDLERS = {
    "ChargePayment": charge_payment,
    "RefundPayment": refund_payment,
}