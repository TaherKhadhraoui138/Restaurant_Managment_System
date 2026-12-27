from typing import Literal, Optional

from pydantic import BaseModel, Field

OrderStatus = Literal["pending", "accepted", "preparing", "ready", "completed", "cancelled"]


class OrderItemInput(BaseModel):
    product_id: str = Field(..., min_length=1)
    quantity: int = Field(..., ge=1, le=100)


class OrderItem(BaseModel):
    product_id: str
    name: str
    unit_price: float
    quantity: int
    subtotal: float


class OrderCreate(BaseModel):
    customer_id: Optional[str] = None
    customer_name: str = Field(..., min_length=1, max_length=120)
    customer_phone: str = Field(default="", max_length=40)
    table_number: str = Field(default="", max_length=20)
    notes: str = Field(default="", max_length=500)
    items: list[OrderItemInput] = Field(..., min_length=1)


class OrderStatusUpdate(BaseModel):
    status: OrderStatus


class OrderModify(BaseModel):
    table_number: Optional[str] = Field(default=None, max_length=20)
    notes: Optional[str] = Field(default=None, max_length=500)
    items: Optional[list[OrderItemInput]] = Field(default=None, min_length=1)


class OrderResponse(BaseModel):
    id: str
    customer_id: str
    customer_name: str
    table_number: str
    notes: str
    status: OrderStatus
    items: list[OrderItem]
    total_amount: float
    created_at: float
    updated_at: float
