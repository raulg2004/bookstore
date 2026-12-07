from datetime import datetime
from sqlalchemy import DateTime, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base

class OrderStatus:
    PENDING = "PENDING"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"

class Order(Base):
    __tablename__="orders"
    id:Mapped[int] = mapped_column(primary_key=True)
    book_id:Mapped[int]
    qty:Mapped[int]
    status:Mapped[str] = mapped_column(String(20), default=OrderStatus.PENDING)
    created_at:Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

class OutboxEvent(Base):
    __tablename__ = "outbox"
    id:Mapped[int] = mapped_column(primary_key=True)
    event_id:Mapped[str] = mapped_column(String(36), unique=True)
    aggregate_id:Mapped[str] = mapped_column(String(50))
    event_type:Mapped[str] = mapped_column(String(50))
    topic:Mapped[str] = mapped_column(String(100))
    payload:Mapped[dict] = mapped_column(JSONB)
    created_at:Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    published_at:Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)