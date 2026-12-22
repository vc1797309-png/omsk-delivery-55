from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


def to_camel(value: str) -> str:
    first, *rest = value.split("_")
    return first + "".join(part.capitalize() for part in rest)


class APIModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="forbid",
        str_strip_whitespace=True,
    )


Role = Literal["owner", "dispatcher", "courier"]
CargoType = Literal[
    "parcel", "water", "perishable", "mixed",
    "pet_food", "farm_box", "meal", "catering", "flowers", "gift",
    "furniture", "appliance", "pallet",
]
ServiceProfile = Literal["farm", "meals", "flowers", "cargo"]
OrderStatus = Literal[
    "new",
    "assigned",
    "in_transit",
    "at_location",
    "delivered",
    "no_answer",
    "returned",
    "cancelled",
]
PaymentMethod = Literal["cash", "sbp", "terminal"]


class LoginInput(APIModel):
    role: Role
    password: str = Field(min_length=1, max_length=120)
    driver_id: int | None = Field(default=None, ge=1)


class CalculationInput(APIModel):
    district: str = Field(min_length=2, max_length=80)
    cargo_type: CargoType
    weight_kg: float = Field(ge=0, le=5000)
    express: bool
    floor: int = Field(ge=1, le=40)
    elevator: bool
    service_profile: ServiceProfile = "farm"
    profile_details: dict[str, Any] = Field(default_factory=dict)


class PublicOrderInput(APIModel):
    customer_name: str = Field(min_length=2, max_length=120)
    customer_phone: str = Field(min_length=7, max_length=30)
    district: str = Field(min_length=2, max_length=80)
    address: str = Field(min_length=5, max_length=240)
    cargo_type: CargoType
    weight_kg: float = Field(ge=0, le=5000)
    volume_m3: float = Field(ge=0, le=100)
    express: bool
    floor: int = Field(ge=1, le=40)
    elevator: bool
    scheduled_at: datetime | None = None
    time_window: str = Field(min_length=5, max_length=40)
    comment: str | None = Field(default=None, max_length=1000)
    service_profile: ServiceProfile = "farm"
    profile_details: dict[str, Any] = Field(default_factory=dict)


class OrderInput(APIModel):
    customer_name: str = Field(min_length=2, max_length=120)
    customer_phone: str = Field(min_length=7, max_length=30)
    district: str = Field(min_length=2, max_length=80)
    address: str = Field(min_length=5, max_length=240)
    cargo_type: CargoType
    weight_kg: float = Field(ge=0, le=5000)
    volume_m3: float = Field(ge=0, le=100)
    total: int = Field(ge=0)
    latitude: float = Field(ge=54, le=56)
    longitude: float = Field(ge=72, le=74)
    express: bool = False
    floor: int = Field(default=1, ge=1, le=40)
    elevator: bool = True
    scheduled_at: datetime | None = None
    time_window: str = Field(min_length=5, max_length=40)
    comment: str | None = Field(default=None, max_length=1000)
    service_profile: ServiceProfile = "farm"
    profile_details: dict[str, Any] = Field(default_factory=dict)


class OrderUpdate(APIModel):
    driver_id: int | None = Field(default=None, ge=1)
    scheduled_at: datetime | None = None
    time_window: str | None = Field(default=None, min_length=5, max_length=40)
    stop_number: int | None = Field(default=None, ge=1, le=100)


class StatusUpdate(APIModel):
    status: OrderStatus
    note: str | None = Field(default=None, max_length=500)
    latitude: float | None = Field(default=None, ge=54, le=56)
    longitude: float | None = Field(default=None, ge=72, le=74)


class PaymentInput(APIModel):
    amount: int = Field(ge=1)
    method: PaymentMethod
    note: str | None = Field(default=None, max_length=240)


class ShiftCloseInput(APIModel):
    actual_cash: int = Field(ge=0)
    note: str | None = Field(default=None, max_length=500)


class ContainerMovementInput(APIModel):
    order_id: int = Field(ge=1)
    issued: int = Field(ge=0, le=100)
    returned: int = Field(ge=0, le=100)
    note: str | None = Field(default=None, max_length=240)


def normalize_phone(value: str) -> str:
    normalized = re.sub(r"[\s()\-]", "", value)
    if not normalized.startswith("+"):
        normalized = f"+{normalized}"
    return normalized
