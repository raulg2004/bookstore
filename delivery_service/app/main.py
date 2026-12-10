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
SERVICE_NAME= os.environ.get("SERVICE_NAME", "delivery")

@asynccontextmanager
async def lifespan(app: FastAPI): #on startup create tables, start the outbox relay and the Kafka consumer threads and after yield stop them
    Base.metadata.create_all(bind=engine)
    stop = threading.Event()
    threading.Thread(target=relay_loop, args=(stop,), daemon=True, name="outbox-relay").start()
    threading.Thread(
        target=run_consumer, args=(stop, GROUP, TOPICS, HANDLERS), daemon=True, name="kafka-consumer"
    ).start()
    yield
    stop.set()

app = FastAPI(title="Delivery service", lifespan=lifespan)
app.include_router(admin.router)

@app.get("/health")
def health(db:Session=Depends(get_db)):
    try:
        db.execute(text("SELECT 1")) #to have a proof that the DB connection works
    except Exception:
        raise HTTPException(status_code=503, detail="unreachable database")
    return {"service": SERVICE_NAME, "status":"Good Bro"}

def _find(db: Session, order_id: int) -> models.Delivery | None: #get the delivery for an order, or None
    return db.scalar(select(models.Delivery).where(models.Delivery.order_id == order_id))

@app.get("/deliveries", response_model=list[schemas.DeliveryOut])
def list_deliveries(db: Session = Depends(get_db)):
    return db.scalars(select(models.Delivery).order_by(models.Delivery.id)).all()

@app.get("/deliveries/{order_id}", response_model=schemas.DeliveryOut)
def get_delivery(order_id: int, db: Session = Depends(get_db)):
    delivery = _find(db, order_id)
    if delivery is None:
        raise HTTPException(status_code=404, detail="Mr. delivery got lost")
    return delivery