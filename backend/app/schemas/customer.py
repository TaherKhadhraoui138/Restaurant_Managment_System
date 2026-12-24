from pydantic import BaseModel, Field


class CustomerCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    phone: str = Field(default="", max_length=40)


class CustomerResponse(BaseModel):
    id: str
    name: str
    phone: str
    created_at: float
    orders_count: int = 0
