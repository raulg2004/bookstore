from datetime import datetime
from pydantic import BaseModel, ConfigDict
class PaymentOut(BaseModel):
    model_config=ConfigDict(from_attributes=True) #lets Pydantic read directly from SQLAlchemy objects
    id:int
    order_id:int
    amount_cents:int
    status:str
    created_at:datetime