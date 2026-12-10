from sqlalchemy import select
from sqlalchemy.orm import Session
from app import models
from app.outbox import add_event

GROUP = "inventory-service"
TOPICS = ["inventory-commands"]  #commands addressed to us
EVENTS = "inventory-events"      #where we send our answers

def reserve_stock(db: Session, cmd: dict) -> None:
    """T1 hold copies of the book for this order"""
    book = db.get(models.Book, cmd["book_id"], with_for_update=True)  #row lock: no double booking

    if book is None:
        status, reason = "FAILED", "unknown book"
    elif book.available < cmd["qty"]:
        status, reason = "FAILED", f"not enough stock (available: {book.available}), try next day boss"
    else:
        book.reserved += cmd["qty"] #only "reserved" goes up, after the saga completes the copies stay reserved, like the sold (available = stock - reserved)
        status, reason = "RESERVED", None

    db.add(models.Reservation( #save the reservation even if it failed, so we keep a record
        order_id=cmd["order_id"], book_id=cmd["book_id"], qty=cmd["qty"], status=status,
    ))

    if status == "RESERVED":
        #inventory knows the price, so it sends the total to the order service
        add_event(db, EVENTS, "StockReserved", cmd["order_id"], amount_cents=book.price_cents * cmd["qty"])
    else:
        add_event(db, EVENTS, "StockFailed", cmd["order_id"], reason=reason)

def release_stock(db: Session, cmd: dict) -> None:
    """C1 the compensation of reserve_stock, it is nnot a rollback, it is a new action"""
    reservation = db.scalar(select(models.Reservation).where(models.Reservation.order_id == cmd["order_id"]))
    if reservation is not None and reservation.status == "RESERVED": #only undo if it really happened, so running it twice is safe
        book = db.get(models.Book, reservation.book_id, with_for_update=True)
        book.reserved -= reservation.qty
        reservation.status = "RELEASED"
    add_event(db, EVENTS, "StockReleased", cmd["order_id"]) #always answer, so the saga can finish even if there was nothing to undo

HANDLERS = {
    "ReserveStock": reserve_stock,
    "ReleaseStock": release_stock,
}