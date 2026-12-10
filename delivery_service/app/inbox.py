from datetime import datetime
from sqlalchemy import DateTime, String, func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Mapped, Session, mapped_column
from app.database import Base

class ProcessedMessage(Base):
    """the inbox is the ids of the messages this service has already handled"""
    __tablename__ = "processed_messages"
    message_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

def claim(db: Session, message_id: str) -> bool:
    """we try to record this message id, True = first time we see it, False = duplicate
    it is a database insert and is thogeder with the same transation, so at roll back is also rolled back"""
    result = db.execute(insert(ProcessedMessage).values(message_id=message_id).on_conflict_do_nothing())
    return result.rowcount == 1