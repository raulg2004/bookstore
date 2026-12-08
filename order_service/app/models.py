from datetime import datetime
from sqlalchemy import JSON, DateTime, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base

class OrderStatus: #what the customer sees
    PENDING = "PENDING" 
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"

class Step:
    """where the saga is right now, the step that we are waiting for"""
    RESERVING_STOCK = "RESERVING_STOCK"  #T1
    CHARGING_PAYMENT = "CHARGING_PAYMENT"  #T2
    CREATING_DELIVERY = "CREATING_DELIVERY"  #T3
    REFUNDING_PAYMENT = "REFUNDING_PAYMENT"  #C2 (compensation of the payment)
    RELEASING_STOCK = "RELEASING_STOCK"  #C1 (compensation of the reservation)
    DONE = "DONE"

class SagaStatus:
    RUNNING = "RUNNING" #RUNNING = going forward, COMPENSATING = undoing, COMPLETED/CANCELLED = finished
    COMPENSATING = "COMPENSATING"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"

class Order(Base):
    __tablename__="orders"
    id:Mapped[int] = mapped_column(primary_key=True)
    book_id:Mapped[int]
    qty:Mapped[int]
    status:Mapped[str] = mapped_column(String(20), default=OrderStatus.PENDING)
    created_at:Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

class SagaState(Base):
    """one row per order: the orchestrator's memory of how far the saga got"""
    __tablename__="saga_state"
    id:Mapped[int] = mapped_column(primary_key=True)
    order_id:Mapped[int] = mapped_column(unique=True, index=True)
    step:Mapped[str] = mapped_column(String(30))
    status:Mapped[str] = mapped_column(String(20))
    reason:Mapped[str | None] = mapped_column(String(200), nullable=True)
    history:Mapped[list] = mapped_column(JSON().with_variant(JSONB(), "postgresql"), default=list) #every event received for this order, in order (JSONB on Postgres)
    updated_at:Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())