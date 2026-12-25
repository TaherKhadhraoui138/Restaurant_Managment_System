from typing import Literal, Optional

from pydantic import BaseModel, Field

UserRole = Literal["EMPLOYEE", "ADMIN", "SUPER_ADMIN"]


class UserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_.-]+$")
    password: str = Field(..., min_length=6, max_length=128)
    role: UserRole = "EMPLOYEE"
    active: bool = True


class UserUpdate(BaseModel):
    role: Optional[UserRole] = None
    active: Optional[bool] = None
    password: Optional[str] = Field(default=None, min_length=6, max_length=128)


class UserResponse(BaseModel):
    id: str
    username: str
    role: UserRole
    active: bool
    created_at: float


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=1, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse
