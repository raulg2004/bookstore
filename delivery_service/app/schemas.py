from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict

class DeliveryCreate(BaseModel):
    order_id:int

class DeliveryUpdate(BaseModel):
    status:Literal["PENDING", "SCHEDULED", "FAILED", "CANCELLED"]

class DeliveryOut(BaseModel):
    model_config = ConfigDict(form_attributes=True)
    id:int
    order_id:int
    status:str
    created_at:datetime