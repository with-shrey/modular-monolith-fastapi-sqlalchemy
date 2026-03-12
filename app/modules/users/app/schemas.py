from __future__ import annotations

from pydantic import BaseModel, EmailStr, field_validator
from pydantic.fields import Field


class RegisterUserRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    display_name: str

    @field_validator("display_name")
    @classmethod
    def display_name_not_empty(cls, v: str) -> str:
        v = v.strip()
        return v


class LoginRequest(BaseModel):
    email: EmailStr
    password: str
