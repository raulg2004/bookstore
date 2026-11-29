from pydantic import BaseModel, ConfigDict

class BookOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    book_id:int
    title:str
    price_cents:int
    stock:int
    reserved:int
    available:int