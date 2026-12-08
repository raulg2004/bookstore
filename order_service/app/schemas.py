from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field
class OrderCreate(BaseModel): #what the client sends
    book_id:int
    qty:int = Field(gt=0)  #must be at least 1
class OrderOut(BaseModel): #what the API returns
    model_config = ConfigDict(from_attributes=True) #lets Pydantic read directly from SQLAlchemy objects
    id:int
    book_id:int
    qty:int
    status:str
    created_at:datetime
class SagaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    order_id:int
    step:str
    status:str
    reason:str | None
    history:list[str]
    updated_at:datetime | None