from datetime import datetime
from pydantic import BaseModel, ConfigDict

class DeliveryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True) #lets Pydantic read directly from SQLAlchemy objects
    id:int
    order_id:int
    status:str
    created_at:datetime