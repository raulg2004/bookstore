#here is decided every next step i nthe saga
#the complete path is ReserveStock -> ChargePayment -> CreateDelivery -> COMPLETED
#if the stock fails there is nothing to undo
#if the payment fails ReleaseStock -> CANCELLED
#if the delivery fails RefundPayment -> ReleaseStock -> CANCELLED
import logging
from functools import wraps
from sqlalchemy import select
from sqlalchemy.orm import Session
from app import models, locks
from app.models import OrderStatus, SagaStatus, Step
from app.outbox import add_event

log = logging.getLogger("order.saga")
GROUP = "order-service"
TOPICS = ["inventory-events", "payment-events", "delivery-events"] #topics we listen to: the answers from the other services
INVENTORY_COMMANDS = "inventory-commands"
PAYMENT_COMMANDS = "payment-commands"
DELIVERY_COMMANDS = "delivery-commands"

def start_saga(db: Session, order: models.Order) -> None:
    """called by POST /orders, in the same transaction that creates the order"""
    db.add(models.SagaState(order_id=order.id,step=Step.RESERVING_STOCK,status=SagaStatus.RUNNING,history=["OrderCreated"]))
    add_event(db, INVENTORY_COMMANDS, "ReserveStock", order.id, book_id=order.book_id, qty=order.qty)

def saga_handler(fn):
    """loads the order and its saga state, writes the event into the history, then calls fn"""
    @wraps(fn)
    def wrapper(db: Session, event: dict) -> None:
        order = db.get(models.Order, event["order_id"])
        state = db.scalar(select(models.SagaState).where(models.SagaState.order_id == event["order_id"]))
        if order is None or state is None:
            log.warning("%s for unknown order %s, ignoring", event["type"], event["order_id"])
            return
        state.history = [*state.history, event["type"]]  #a new list, so SQLAlchemy notices the change
        fn(db, event, order, state)
        log.info("Order %s: %s -> step=%s status=%s", order.id, event["type"], state.step, state.status)
    return wrapper

def _start_compensation(state: models.SagaState, first_step: str, reason: str) -> None:
    """switch the saga to undo th ethings and remember why it failed"""
    state.status = SagaStatus.COMPENSATING
    state.step = first_step
    state.reason = reason

def _cancel(db: Session, order: models.Order, state: models.SagaState) -> None:
    """final state after the saga was undone"""
    order.status = OrderStatus.CANCELLED
    state.status = SagaStatus.CANCELLED
    state.step = Step.DONE
    locks.release_after_commit(db, order.book_id, order.id)  #the saga is over so the book is free again



#the forward steps
@saga_handler #T1
def on_stock_reserved(db, event, order, state):
    state.step = Step.CHARGING_PAYMENT
    add_event(db, PAYMENT_COMMANDS, "ChargePayment", order.id, amount_cents=event["amount_cents"]) #amount_cents comes from inventory (price × qty)

@saga_handler #T2
def on_payment_charged(db, event, order, state):
    state.step = Step.CREATING_DELIVERY
    add_event(db, DELIVERY_COMMANDS, "CreateDelivery", order.id)
 
@saga_handler #T3
def on_delivery_created(db, event, order, state):
    order.status = OrderStatus.COMPLETED
    state.status = SagaStatus.COMPLETED
    state.step = Step.DONE
    locks.release_after_commit(db, order.book_id, order.id)



#here are the compesatitons
@saga_handler
def on_stock_failed(db, event, order, state):
    #T1 failed, so there is nothing to undo
    state.reason = event["reason"]
    _cancel(db, order, state)

@saga_handler
def on_payment_failed(db, event, order, state):
    #T2 failed: undo T1
    _start_compensation(state, Step.RELEASING_STOCK, event["reason"])
    add_event(db, INVENTORY_COMMANDS, "ReleaseStock", order.id)

@saga_handler
def on_delivery_failed(db, event, order, state):
    #T3 failed: undo T2, then T1
    _start_compensation(state, Step.REFUNDING_PAYMENT, event["reason"])
    add_event(db, PAYMENT_COMMANDS, "RefundPayment", order.id)



#compesations are finished
@saga_handler
def on_payment_refunded(db, event, order, state):
    state.step = Step.RELEASING_STOCK
    add_event(db, INVENTORY_COMMANDS, "ReleaseStock", order.id)

@saga_handler
def on_stock_released(db, event, order, state):
    _cancel(db, order, state)

HANDLERS = {   #which function handles which incoming event
    "StockReserved":on_stock_reserved,
    "StockFailed":on_stock_failed,
    "PaymentCharged":on_payment_charged,
    "PaymentFailed":on_payment_failed,
    "DeliveryCreated":on_delivery_created,
    "DeliveryFailed":on_delivery_failed,
    "PaymentRefunded":on_payment_refunded,
    "StockReleased":on_stock_released,
}