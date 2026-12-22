from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Driver(Base):
    __tablename__ = "od_drivers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str] = mapped_column(String(32), nullable=False)
    vehicle: Mapped[str] = mapped_column(String(120), nullable=False)
    capacity_kg: Mapped[float] = mapped_column(Float, default=150.0, nullable=False)
    capacity_m3: Mapped[float] = mapped_column(Float, default=2.0, nullable=False)
    payout_percent: Mapped[float] = mapped_column(Float, default=20.0, nullable=False)
    latitude: Mapped[float] = mapped_column(Float, default=54.9893, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, default=73.3682, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    users: Mapped[list["User"]] = relationship(back_populates="driver")
    orders: Mapped[list["DeliveryOrder"]] = relationship(back_populates="driver")
    settlements: Mapped[list["ShiftSettlement"]] = relationship(back_populates="driver")


class User(Base):
    __tablename__ = "od_users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(190), unique=True, nullable=False)
    phone: Mapped[str] = mapped_column(String(32), nullable=False)
    role: Mapped[str] = mapped_column(String(24), nullable=False)
    driver_id: Mapped[int | None] = mapped_column(ForeignKey("od_drivers.id"), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    driver: Mapped[Driver | None] = relationship(back_populates="users")


class Customer(Base):
    __tablename__ = "od_customers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    orders: Mapped[list["DeliveryOrder"]] = relationship(back_populates="customer")
    movements: Mapped[list["ContainerMovement"]] = relationship(back_populates="customer")


class Tariff(Base):
    __tablename__ = "od_tariffs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    district: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    base_price: Mapped[int] = mapped_column(Integer, nullable=False)
    included_weight_kg: Mapped[float] = mapped_column(Float, default=15.0, nullable=False)
    extra_kg_price: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    express_fee: Mapped[int] = mapped_column(Integer, default=250, nullable=False)
    floor_fee: Mapped[int] = mapped_column(Integer, default=40, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class DeliveryOrder(Base):
    __tablename__ = "od_orders"
    __table_args__ = (
        Index("ix_od_orders_status_schedule", "status", "scheduled_at"),
        Index("ix_od_orders_driver_schedule", "driver_id", "scheduled_at"),
        Index("ix_od_orders_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_number: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    tracking_token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    customer_id: Mapped[int] = mapped_column(ForeignKey("od_customers.id"), nullable=False)
    driver_id: Mapped[int | None] = mapped_column(ForeignKey("od_drivers.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="new", nullable=False)
    district: Mapped[str] = mapped_column(String(100), nullable=False)
    address: Mapped[str] = mapped_column(String(240), nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    cargo_type: Mapped[str] = mapped_column(String(40), default="parcel", nullable=False)
    service_profile: Mapped[str] = mapped_column(String(24), default="farm", nullable=False, index=True)
    profile_details: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    weight_kg: Mapped[float] = mapped_column(Float, default=5.0, nullable=False)
    volume_m3: Mapped[float] = mapped_column(Float, default=0.04, nullable=False)
    floor: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    has_elevator: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_express: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    total: Mapped[int] = mapped_column(Integer, nullable=False)
    time_window: Mapped[str] = mapped_column(String(40), nullable=False)
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    stop_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    comments: Mapped[str | None] = mapped_column(Text, nullable=True)
    containers_issued: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    containers_returned: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    customer: Mapped[Customer] = relationship(back_populates="orders")
    driver: Mapped[Driver | None] = relationship(back_populates="orders")
    events: Mapped[list["OrderEvent"]] = relationship(back_populates="order", cascade="all, delete-orphan")
    payments: Mapped[list["Payment"]] = relationship(back_populates="order", cascade="all, delete-orphan")
    proofs: Mapped[list["DeliveryProof"]] = relationship(back_populates="order", cascade="all, delete-orphan")
    container_movements: Mapped[list["ContainerMovement"]] = relationship(back_populates="order")


class OrderEvent(Base):
    __tablename__ = "od_order_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("od_orders.id"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    actor_name: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    order: Mapped[DeliveryOrder] = relationship(back_populates="events")


class Payment(Base):
    __tablename__ = "od_payments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("od_orders.id"), nullable=False, index=True)
    driver_id: Mapped[int | None] = mapped_column(ForeignKey("od_drivers.id"), nullable=True, index=True)
    method: Mapped[str] = mapped_column(String(24), nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    note: Mapped[str | None] = mapped_column(String(200), nullable=True)
    collected_by: Mapped[str] = mapped_column(String(120), nullable=False, default="Демо-система")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    order: Mapped[DeliveryOrder] = relationship(back_populates="payments")


class DeliveryProof(Base):
    __tablename__ = "od_delivery_proofs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("od_orders.id"), nullable=False, index=True)
    storage_backend: Mapped[str] = mapped_column(String(20), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(500), nullable=False)
    content_type: Mapped[str] = mapped_column(String(40), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    order: Mapped[DeliveryOrder] = relationship(back_populates="proofs")


class ContainerMovement(Base):
    __tablename__ = "od_container_movements"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("od_customers.id"), nullable=False, index=True)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("od_orders.id"), nullable=True, index=True)
    issued: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    returned: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    note: Mapped[str | None] = mapped_column(String(240), nullable=True)
    actor_name: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    customer: Mapped[Customer] = relationship(back_populates="movements")
    order: Mapped[DeliveryOrder | None] = relationship(back_populates="container_movements")


class ShiftSettlement(Base):
    __tablename__ = "od_shift_settlements"
    __table_args__ = (
        UniqueConstraint("driver_id", "shift_date", name="uq_od_settlement_driver_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    driver_id: Mapped[int] = mapped_column(ForeignKey("od_drivers.id"), nullable=False)
    shift_date: Mapped[date] = mapped_column(Date, nullable=False)
    expected_cash: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    actual_cash: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    sbp_total: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    terminal_total: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    payout: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cash_due: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    closed_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    driver: Mapped[Driver] = relationship(back_populates="settlements")


class Activity(Base):
    __tablename__ = "od_activity"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor_name: Mapped[str] = mapped_column(String(120), nullable=False)
    action: Mapped[str] = mapped_column(String(120), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(40), nullable=False)
    entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    description: Mapped[str] = mapped_column(String(300), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
