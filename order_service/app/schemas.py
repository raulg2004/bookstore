from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field

class OrderCreate(BaseModel):
    book_id:int
    qty:int = Field(gt=0)  #must be at least 1

class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id:int
    book_id:int
    qty:int
    status:str
    created_at:datetime

class FaultsIn(BaseModel):
    crash_after_commit:bool

class OutboxOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id:int
    event_id:str
    aggregate_id:str
    event_type:str
    created_at:datetime
    published_at:datetime | None