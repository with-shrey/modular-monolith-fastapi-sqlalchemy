from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import BaseModel, EmailStr, field_validator

if TYPE_CHECKING:
    from decimal import Decimal

# Common ISO 4217 currency codes
_VALID_CURRENCIES = {
    "USD",
    "EUR",
    "GBP",
    "JPY",
    "AUD",
    "CAD",
    "CHF",
    "CNY",
    "HKD",
    "SGD",
    "SEK",
    "NOK",
    "DKK",
    "NZD",
    "MXN",
    "INR",
    "BRL",
    "ZAR",
    "THB",
    "TWD",
    "KRW",
    "IDR",
    "MYR",
    "PHP",
    "VND",
    "AED",
    "SAR",
    "TRY",
    "PLN",
    "CZK",
}

_E164_PATTERN = r"^\+[1-9]\d{1,14}$"


class Money(BaseModel):
    model_config = {"frozen": True}

    amount: Decimal
    currency: str

    @field_validator("amount")
    @classmethod
    def amount_must_be_positive(cls, v: Decimal) -> Decimal:
        if v <= 0:
            raise ValueError("amount must be positive")
        return v

    @field_validator("currency")
    @classmethod
    def currency_must_be_valid(cls, v: str) -> str:
        upper = v.upper()
        if upper not in _VALID_CURRENCIES:
            raise ValueError(f"invalid currency code: {v!r}")
        return upper


class Email(BaseModel):
    model_config = {"frozen": True}

    value: EmailStr


class PhoneNumber(BaseModel):
    model_config = {"frozen": True}

    value: str

    @field_validator("value")
    @classmethod
    def must_be_e164(cls, v: str) -> str:
        import re

        if not re.match(_E164_PATTERN, v):
            raise ValueError(
                f"phone number must be in E.164 format (e.g. +12025551234), got: {v!r}"
            )
        return v
