from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.shared_kernel.domain.value_objects import Email, Money, PhoneNumber


class TestMoney:
    def test_valid_money(self) -> None:
        m = Money(amount=Decimal("10.00"), currency="USD")
        assert m.amount == Decimal("10.00")
        assert m.currency == "USD"

    def test_zero_amount_rejected(self) -> None:
        with pytest.raises(ValidationError):
            Money(amount=Decimal("0"), currency="USD")

    def test_negative_amount_rejected(self) -> None:
        with pytest.raises(ValidationError):
            Money(amount=Decimal("-5"), currency="USD")

    def test_invalid_currency_rejected(self) -> None:
        with pytest.raises(ValidationError):
            Money(amount=Decimal("10"), currency="XXX")

    def test_currency_normalized_to_uppercase(self) -> None:
        m = Money(amount=Decimal("1"), currency="usd")
        assert m.currency == "USD"

    def test_frozen(self) -> None:
        m = Money(amount=Decimal("10"), currency="EUR")
        with pytest.raises(ValidationError):
            m.amount = Decimal("20")  # type: ignore[misc]


class TestEmail:
    def test_valid_email(self) -> None:
        e = Email(value="user@example.com")
        assert "user@example.com" in e.value

    def test_invalid_email_rejected(self) -> None:
        with pytest.raises(ValidationError):
            Email(value="not-an-email")


class TestPhoneNumber:
    def test_valid_e164(self) -> None:
        p = PhoneNumber(value="+12025551234")
        assert p.value == "+12025551234"

    def test_missing_plus_rejected(self) -> None:
        with pytest.raises(ValidationError):
            PhoneNumber(value="12025551234")

    def test_letters_rejected(self) -> None:
        with pytest.raises(ValidationError):
            PhoneNumber(value="+1abc5551234")

    def test_too_short_rejected(self) -> None:
        with pytest.raises(ValidationError):
            PhoneNumber(value="+1")
