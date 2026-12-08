from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.models import Book

SEED_BOOKS = [{"book_id": 1, "title": "A way out", "price_cents": 3999, "stock": 10},
    {"book_id": 2, "title": "Cool things", "price_cents": 5499, "stock": 8},
    {"book_id": 3, "title": "How to be something", "price_cents": 4299, "stock": 12},
    {"book_id": 4, "title": "Decent book", "price_cents": 4799, "stock": 5},
    {"book_id": 5, "title": "Funny book", "price_cents": 5999, "stock": 3},
]

def seed_books(db:Session) -> None:
    """fills the books table with demo data on first start; does nothing if books already exist"""
    already_seeded = db.scalar(select(func.count()).select_from(Book)) > 0
    if already_seeded:
        return
    db.add_all([Book(**data) for data in SEED_BOOKS])
    db.commit() 