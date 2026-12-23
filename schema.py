"""Payment boundary shared by the pipeline, dashboard, and offline replay."""

from datetime import UTC
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
)

Identifier = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$"
    ),
]


class Payment(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    customer_id: Identifier
    device_id: Identifier
    merchant_id: Identifier | None = None
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2, allow_inf_nan=False)
    transaction_type: Literal["UPI", "ATM", "CARD", "TRANSFER"]
    location: str = Field(
        min_length=1, max_length=80, pattern=r"^[\p{L}][\p{L}\p{M} .'-]*$"
    )
    new_device: int = Field(strict=True, ge=0, le=1)
    failed_attempts: int = Field(strict=True, ge=0, le=1000)


class Transaction(Payment):
    transaction_id: Identifier
    timestamp: AwareDatetime

    @field_validator("timestamp", mode="before")
    @classmethod
    def require_iso_time(cls, value):
        if not isinstance(value, str) or "T" not in value:
            raise ValueError("Use an ISO 8601 timestamp with timezone")
        return value

    @field_validator("timestamp")
    @classmethod
    def check_window(cls, value):
        if not 2 <= value.year <= 9998:
            raise ValueError("Timestamp outside the supported history window")
        return value

    def record(self):
        data = self.model_dump()
        data["timestamp"] = self.timestamp.astimezone(UTC).isoformat(
            timespec="microseconds"
        )
        data["amount"] = float(self.amount)
        return data
