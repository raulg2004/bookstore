from sqlalchemy import CheckConstraint, String
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base

class Book(Base):
    __tablename__ = "books"
    book_id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    price_cents: Mapped[int]
    stock: Mapped[int] = mapped_column(default=0)
    reserved: Mapped[int] = mapped_column(default=0)
    #refusing impossible stares like reserving more than owned
    __table_args__ = (CheckConstraint("stock >= 0", name="ck_stock_non_negative"),
                      CheckConstraint("reserved >= 0", name="ck_reserved_non_negative"),
                      CheckConstraint("reserved <= stock", name="ck_reserved_within_stock"))

    @property
    def available(self) -> int:
        return self.stock - self.reserved