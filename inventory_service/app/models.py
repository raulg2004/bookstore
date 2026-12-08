from sqlalchemy import CheckConstraint, DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base
from datetime import datetime

class Book(Base):
    __tablename__ = "books"
    book_id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    price_cents: Mapped[int]
    # stock = copies we own, reserved = copies held for orders still in progress
    stock: Mapped[int] = mapped_column(default=0)
    reserved: Mapped[int] = mapped_column(default=0)
    #refusing impossible states like reserving more than owned
    __table_args__ = (CheckConstraint("stock >= 0", name="ck_stock_non_negative"),
                      CheckConstraint("reserved >= 0", name="ck_reserved_non_negative"),
                      CheckConstraint("reserved <= stock", name="ck_reserved_within_stock"))

    @property
    def available(self) -> int:
        """copies that can still be reserved"""
        return self.stock - self.reserved
class Reservation(Base):
    __tablename__ = "reservations"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(unique=True, index=True)
    book_id: Mapped[int]
    qty: Mapped[int]
    status: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())