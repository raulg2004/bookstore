import os
import logging
import threading
from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from app.database import Base, engine, get_db
from contextlib import asynccontextmanager
from app import admin, models, schemas
from app.consumer import run_consumer
from app.handlers import GROUP, HANDLERS, TOPICS
from app.outbox import relay_loop

logging.basicConfig(level=logging.INFO)
SERVICE_NAME= os.environ.get("SERVICE_NAME", "payment")

@asynccontextmanager
async def lifespan(app: FastAPI): #on startup create tables, start the outbox relay and the Kafka consumer threads and after yield stop them
    Base.metadata.create_all(bind=engine)
    stop = threading.Event()
    threading.Thread(target=relay_loop, args=(stop,), daemon=True, name="outbox-relay").start()
    threading.Thread(
        target=run_consumer, args=(stop, GROUP, TOPICS, HANDLERS), daemon=True, name="kafka-consumer").start()
    yield
    stop.set()

app = FastAPI(title="Payment service", lifespan=lifespan)
app.include_router(admin.router)

@app.get("/health")
def health(db:Session=Depends(get_db)):
    try:
        db.execute(text("SELECT 1")) #to have a proof that the DB connection works
    except Exception:
        raise HTTPException(status_code=503, detail="unreachable database")
    return {"service": SERVICE_NAME, "status":"Good Bro"}

@app.post("/payments", response_model=schemas.PaymentOut, status_code=201)
def create_payment(payload: schemas.PaymentCreate, db: Session = Depends(get_db)):
    exists = db.scalar(select(models.Payment).where(models.Payment.order_id == payload.order_id))
    if exists:
        raise HTTPException(status_code=409, detail="Payment already exists for this order")
    payment = models.Payment(order_id=payload.order_id, amount_cents=payload.amount_cents)
    db.add(payment)
    db.commit()
    db.refresh(payment)
    return payment

@app.get("/payments", response_model=list[schemas.PaymentOut])
def list_payments(db: Session = Depends(get_db)):
    return db.scalars(select(models.Payment).order_by(models.Payment.id)).all()

@app.get("/payments/{order_id}", response_model=schemas.PaymentOut)
def get_payment(order_id: int, db: Session = Depends(get_db)):
    payment = db.scalar(select(models.Payment).where(models.Payment.order_id == order_id))
    if payment is None:
        raise HTTPException(status_code=404, detail="Payment not found :( ")
    return payment

@app.patch("/payments/{order_id}", response_model=schemas.PaymentOut)
def update_payment(order_id: int, payload: schemas.PaymentUpdate, db: Session = Depends(get_db)):
    payment = db.scalar(select(models.Payment).where(models.Payment.order_id == order_id))
    if payment is None:
        raise HTTPException(status_code=404, detail="Payment not found :( ")
    payment.status = payload.status
    db.commit()
    db.refresh(payment)
    return payment