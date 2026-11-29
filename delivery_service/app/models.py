from datetime import datetime
from sqlalchemy import DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base

class DeliveryStatus:
    PENDING = "PENDING"
    SCHEDULED = "SCHEDULED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"

class Delivery(Base):
    __tablename__="deliveries"
    id:Mapped[int] = mapped_column(primary_key=True)
    order_id:Mapped[int] = mapped_column(unique=True, index=True)
    status:Mapped[str] = mapped_column(String(20), default=DeliveryStatus.PENDING)
    created_at:Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())