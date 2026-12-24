from typing import Optional

from pydantic import BaseModel, Field


class ProductCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    category: str = Field(..., min_length=1, max_length=60)
    price: float = Field(..., gt=0)
    description: str = Field(default="", max_length=500)
    available: bool = True


class ProductUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    category: Optional[str] = Field(default=None, min_length=1, max_length=60)
    price: Optional[float] = Field(default=None, gt=0)
    description: Optional[str] = Field(default=None, max_length=500)
    available: Optional[bool] = None


class ProductResponse(BaseModel):
    id: str
    name: str
    category: str
    price: float
    description: str
    available: bool
    created_at: float
    updated_at: float
