import os
import logging
import threading
import uuid
from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from app.database import Base, engine, get_db
from app import admin, models, schemas
from contextlib import asynccontextmanager
from app.faults import SimulatedCrash, faults
from app.handlers import GROUP, HANDLERS, TOPICS, start_saga
from app.kafka_client import publish
from app.consumer import run_consumer
from app.outbox import relay_loop

logging.basicConfig(level=logging.INFO)

SERVICE_NAME= os.environ.get("SERVICE_NAME", "order")

@asynccontextmanager
async def lifespan(app: FastAPI):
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
    order = models.Order(book_id=payload.book_id, qty=payload.qty)
    db.add(order)
    db.flush()  #gives the order its id, but nothing is committed yet
    start_saga(db, order)  #saga state + the first command (ReserveStock) go into the outbox
    db.commit()  #order + saga state + outbox row become permanent together, or not at all
    db.refresh(order)

    if faults.crash_after_commit:
        #now it is harmless, the first command is safe in the outbox
        raise SimulatedCrash("process died after the commit")

    return order

@app.get("/orders", response_model=list[schemas.OrderOut])
def list_orders(db: Session = Depends(get_db)):
    return db.scalars(select(models.Order).order_by(models.Order.id)).all()

@app.get("/orders/{order_id}", response_model=schemas.OrderOut)
def get_order(order_id: int, db: Session = Depends(get_db)):
    order = db.get(models.Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    return order

@app.get("/orders/{order_id}/saga", response_model=schemas.SagaOut)
def get_saga(order_id: int, db: Session = Depends(get_db)):
    state = db.scalar(select(models.SagaState).where(models.SagaState.order_id == order_id))
    if state is None:
        raise HTTPException(status_code=404, detail="Saga not found")
    return state