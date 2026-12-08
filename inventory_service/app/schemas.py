from pydantic import BaseModel, ConfigDict
from datetime import datetime

class BookOut(BaseModel):
    model_config = ConfigDict(from_attributes=True) #lets Pydantic read directly from SQLAlchemy objects
    book_id:int
    title:str
    price_cents:int
    stock:int
    reserved:int
    available:int

class ReservationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id:int
    order_id:int
    book_id:int
    qty:int
    status:str
    created_at:datetime