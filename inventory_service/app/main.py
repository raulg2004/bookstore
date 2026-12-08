import os
import logging
import threading
from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from app.database import Base, SessionLocal, engine, get_db
from app import admin, models, schemas
from app.seed import seed_books
from app.handlers import GROUP, HANDLERS, TOPICS
from app.consumer import run_consumer
from app.outbox import relay_loop

logging.basicConfig(level=logging.INFO)
SERVICE_NAME= os.environ.get("SERVICE_NAME", "inventory")

@asynccontextmanager
async def lifespan(app: FastAPI): #on startup create tables, start the outbox relay and the Kafka consumer threads and after yield stop them
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_books(db)
    stop = threading.Event()
    threading.Thread(target=relay_loop, args=(stop,), daemon=True, name="outbox-relay").start()
    threading.Thread(
        target=run_consumer, args=(stop, GROUP, TOPICS, HANDLERS), daemon=True, name="kafka-consumer").start()
    yield
    stop.set()

app = FastAPI(title="Inventory service", lifespan=lifespan)
app.include_router(admin.router)

@app.get("/health")
def health(db:Session=Depends(get_db)):
    try:
        db.execute(text("SELECT 1")) #to have a proof that the DB connection works
    except Exception:
        raise HTTPException(status_code=503, detail="unreachable database")
    return {"service": SERVICE_NAME, "status":"Good Bro"}

@app.get("/books", response_model=list[schemas.BookOut])
def list_books(db: Session = Depends(get_db)):
    return db.scalars(select(models.Book).order_by(models.Book.book_id)).all()

@app.get("/books/{book_id}", response_model=schemas.BookOut)
def get_book(book_id: int, db: Session = Depends(get_db)):
    book = db.get(models.Book, book_id)
    if book is None:
        raise HTTPException(status_code=404, detail="Theeeeee book is not found lol")
    return book

@app.get("/reservations", response_model=list[schemas.ReservationOut])
def list_reservations(db: Session = Depends(get_db)):
    return db.scalars(select(models.Reservation).order_by(models.Reservation.id)).all()