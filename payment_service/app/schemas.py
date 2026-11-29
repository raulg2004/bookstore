from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

class PaymentCreate(BaseModel):
    order_id:int
    amounnt_cents: int = Field(gt=0)

class PaymentUpdate(BaseModel):
    status:Literal["PENDING", "CHARGED", "FAILED", "REFUNDED"]

class PaymentOut(BaseModel):
    model_config=ConfigDict(from_attributes=True)
    id:int
    order_id:int
    amount_cents:int
    status:str
    created_at:datetime