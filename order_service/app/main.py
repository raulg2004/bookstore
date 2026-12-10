import os
import logging
import threading
import redis
from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from app.database import Base, engine, get_db
from app import admin, locks, models, schemas
from contextlib import asynccontextmanager
from app.faults import SimulatedCrash, faults
from app.handlers import GROUP, HANDLERS, TOPICS, start_saga
from app.consumer import run_consumer
from app.outbox import relay_loop

logging.basicConfig(level=logging.INFO)

SERVICE_NAME= os.environ.get("SERVICE_NAME", "order")

@asynccontextmanager
async def lifespan(app: FastAPI): #on startup create tables, start the outbox relay and the Kafka consumer threads and after yield stop them
    Base.metadata.create_all(bind=engine)
    stop = threading.Event()
    threading.Thread(target=relay_loop, args=(stop,), daemon=True, name="outbox-relay").start()
    threading.Thread(
        target=run_consumer, args=(stop, GROUP, TOPICS, HANDLERS), daemon=True, name="kafka-consumer").start()
    yield
    stop.set()

app = FastAPI(title="Order service", lifespan=lifespan)
app.include_router(admin.router)

@app.get("/health")
def health(db:Session=Depends(get_db)):
    try:
        db.execute(text("SELECT 1")) #to have a proof that the DB connection works
    except Exception:
        raise HTTPException(status_code=503, detail="unreachable database")
    return {"service": SERVICE_NAME, "status":"Good Bro"}

@app.post("/orders", response_model=schemas.OrderOut, status_code=201)
def create_order(payload: schemas.OrderCreate, db: Session = Depends(get_db)):
    """creates the order and starts the saga and returns right away with PENDING, the result comes later with Kafka"""
    order = models.Order(book_id=payload.book_id, qty=payload.qty)
    db.add(order)
    db.flush()  #gives the order its id, but nothing is committed yet
    #one running saga per book
    if not faults.disable_isolation:
        try:
            holder = locks.acquire_book(order.book_id, order.id)
        except redis.RedisError:
            db.rollback()
            raise HTTPException(status_code=503, detail="lock service Redis is taking a nap, try again later")
        if holder is not None:
            db.rollback()  #nothing was saved and the order is simply refused
            who = "another order" if holder == -1 else f"order {holder}"  #-1 = busy, but the holder could not be read
            raise HTTPException(
                status_code=409,
                detail=f"book {order.book_id} is locked by {who} its saga isn't done yet, give it a sec")
    try:
        start_saga(db, order)  #saga state + the first command (ReserveStock) go into the outbox
        db.commit()  #order + saga state + outbox row become permanent together, or not at all
    except Exception:
        locks.release_book(order.book_id, order.id)  #the order was not saved, so do not keep the book locked
        raise
    db.refresh(order) #reload to get fields set by the DB 

    if faults.crash_after_commit:
        #now it is harmless, the first command is safe in the outbox
        raise SimulatedCrash("process died after the commit rip")
    return order

@app.get("/orders", response_model=list[schemas.OrderOut])
def list_orders(db: Session = Depends(get_db)):
    return db.scalars(select(models.Order).order_by(models.Order.id)).all()

@app.get("/orders/{order_id}", response_model=schemas.OrderOut)
def get_order(order_id: int, db: Session = Depends(get_db)):
    order = db.get(models.Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found, u sure there was one???")
    return order

@app.get("/orders/{order_id}/saga", response_model=schemas.SagaOut)
def get_saga(order_id: int, db: Session = Depends(get_db)): # shows how far the saga got
    state = db.scalar(select(models.SagaState).where(models.SagaState.order_id == order_id))
    if state is None:
        raise HTTPException(status_code=404, detail="Saga here, just silence...")
    return state