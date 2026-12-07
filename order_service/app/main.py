import os
import logging
from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from app.database import Base, engine, get_db
from app import models, schemas
from contextlib import asynccontextmanager
from app.faults import SimulatedCrash, faults
from app.kafka_client import publish

logging.basicConfig(level=logging.INFO)

SERVICE_NAME= os.environ.get("SERVICE_NAME", "order")

@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield

app = FastAPI(title="Order service", lifespan=lifespan)

@app.get("/health")
def health(db:Session=Depends(get_db)):
    try:
        db.execute(text("SELECT 1")) #to have a proof that the DB connection works
    except Exception:
        raise HTTPException(status_code=503, detail="unreachable database")
    return {"service": SERVICE_NAME, "status":"Good Bro"}

@app.post("/orders", response_model=schemas.OrderOut, status_code=201)
def create_order(payload: schemas.OrderCreate, db: Session = Depends(get_db)):
    order = models.Order(book_id=payload.book_id, qty=payload.qty)  #defaults to PENDING
    db.add(order)
    db.commit()   #savin it to out database
    db.refresh(order)  #reload id / status / created_at from the DB
    if faults.crash_after_commit:
        raise SimulatedCrash("process died between the DB commit and the Kafka send")
    publish("order-events", key=str(order.id), payload={"type":"OrderCreated", "order_id":order.id, "book_id":order.book_id, "qty":order.qty,},)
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

@app.get("/admin/faults")
def get_faults():
    return {"crash_after_commit": faults.crash_after_commit}

@app.put("/admin/faults")
def set_faults(body: schemas.FaultsIn):
    faults.crash_after_commit = body.crash_after_commit
    return {"crash_after_commit": faults.crash_after_commit}