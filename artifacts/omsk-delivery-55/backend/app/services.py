from __future__ import annotations

import math
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from .config import APP_BASE_PATH, DEMO_ENABLED
from .models import (
    Activity,
    ContainerMovement,
    Customer,
    DeliveryOrder,
    DeliveryProof,
    Driver,
    OrderEvent,
    Payment,
    ShiftSettlement,
    Tariff,
    User,
)
from .profiles import get_profile, subscription_discount
from .security import tracking_token_for, tracking_token_hash

OMS_TIMEZONE = ZoneInfo("Asia/Omsk")
ACTIVE_STATUSES = {"assigned", "in_transit", "at_location", "no_answer"}
STATUS_LABELS = {
    "new": "Новый",
    "assigned": "Назначен курьер",
    "in_transit": "В пути",
    "at_location": "У адреса",
    "delivered": "Доставлен",
    "no_answer": "Не удалось связаться",
    "returned": "Возвращён",
    "cancelled": "Отменён",
}

DISTRICT_COORDINATES = {
    "Центральный округ": (54.9893, 73.3682),
    "Ленинский округ": (54.9232, 73.3877),
    "Октябрьский округ": (54.9851, 73.4080),
    "Советский округ": (55.0374, 73.2871),
    "Кировский округ": (54.9664, 73.2428),
}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def today_range() -> tuple[datetime, datetime, date]:
    local_now = datetime.now(OMS_TIMEZONE)
    local_start = datetime.combine(local_now.date(), time.min, tzinfo=OMS_TIMEZONE)
    local_end = local_start + timedelta(days=1)
    return local_start.astimezone(timezone.utc), local_end.astimezone(timezone.utc), local_now.date()


def add_activity(
    db: Session,
    actor: str,
    action: str,
    details: str,
    entity_type: str,
    entity_id: int | None = None,
) -> None:
    db.add(
        Activity(
            actor_name=actor,
            action=action,
            description=details,
            entity_type=entity_type,
            entity_id=entity_id,
        )
    )


def get_tariff(db: Session, district: str) -> Tariff:
    tariff = db.scalar(select(Tariff).where(Tariff.district == district, Tariff.is_active.is_(True)))
    if tariff:
        return tariff
    raise HTTPException(status_code=400, detail="Для выбранного района тариф пока не настроен.")


def calculate_estimate(
    db: Session,
    district: str,
    weight_kg: float,
    express: bool,
    floor: int,
    elevator: bool,
    service_profile: str = "farm",
    profile_details: dict | None = None,
) -> dict[str, int | str]:
    tariff = get_tariff(db, district)
    profile = get_profile(service_profile)
    details = profile_details or {}
    discount = subscription_discount(service_profile, details)
    base_price = round(tariff.base_price * profile["factor"] * (1 - discount))
    weight_charge = math.ceil(
        max(0.0, weight_kg - tariff.included_weight_kg)
        * tariff.extra_kg_price
        * profile["weight_factor"]
    )
    express_fee = profile["express_fee"] if express else 0
    floor_fee = round(max(0, floor - 1) * tariff.floor_fee * profile["floor_factor"]) if not elevator else 0
    return {
        "district": tariff.district,
        "basePrice": base_price,
        "weightCharge": weight_charge,
        "expressFee": express_fee,
        "floorFee": floor_fee,
        "total": base_price + weight_charge + express_fee + floor_fee,
    }


def _payment_total(order: DeliveryOrder) -> int:
    return sum(payment.amount for payment in order.payments)


def serialize_order(order: DeliveryOrder) -> dict:
    paid = _payment_total(order)
    if paid >= order.total:
        payment_status = "paid"
    elif paid:
        payment_status = "partial"
    else:
        payment_status = "unpaid"
    return {
        "id": order.id,
        "orderNumber": order.order_number,
        "customerName": order.customer.name,
        "customerPhone": order.customer.phone,
        "address": order.address,
        "district": order.district,
        "latitude": order.latitude,
        "longitude": order.longitude,
        "cargoType": order.cargo_type,
        "serviceProfile": order.service_profile,
        "profileDetails": order.profile_details or {},
        "status": order.status,
        "scheduledAt": as_utc(order.scheduled_at),
        "timeWindow": order.time_window,
        "total": order.total,
        "weightKg": order.weight_kg,
        "volumeM3": order.volume_m3,
        "driverId": order.driver_id,
        "driverName": order.driver.name if order.driver else None,
        "paymentStatus": payment_status,
        "containersIssued": order.containers_issued,
        "containersReturned": order.containers_returned,
        "proofAvailable": bool(order.proofs),
        "createdAt": as_utc(order.created_at),
    }


def serialize_event(event: OrderEvent) -> dict:
    return {
        "status": event.status,
        "label": STATUS_LABELS.get(event.status, event.status),
        "timestamp": as_utc(event.created_at),
        "note": None,
    }


def serialize_payment(payment: Payment) -> dict:
    return {
        "id": payment.id,
        "orderId": payment.order_id,
        "amount": payment.amount,
        "method": payment.method,
        "collectedAt": as_utc(payment.created_at),
        "collectedBy": payment.collected_by,
    }


def serialize_proof(proof: DeliveryProof, customer_visible: bool) -> dict:
    return {
        "id": proof.id,
        "orderId": proof.order_id,
        "contentType": proof.content_type,
        "size": proof.size_bytes,
        "uploadedAt": as_utc(proof.created_at),
        "availableToCustomer": customer_visible,
    }


def order_detail(db: Session, order: DeliveryOrder) -> dict:
    events = db.scalars(
        select(OrderEvent).where(OrderEvent.order_id == order.id).order_by(OrderEvent.created_at.asc(), OrderEvent.id.asc())
    ).all()
    payments = db.scalars(
        select(Payment).where(Payment.order_id == order.id).order_by(Payment.created_at.asc(), Payment.id.asc())
    ).all()
    proof = db.scalar(
        select(DeliveryProof).where(DeliveryProof.order_id == order.id).order_by(DeliveryProof.created_at.desc())
    )
    return {
        "order": serialize_order(order),
        "timeline": [serialize_event(event) for event in events],
        "payments": [serialize_payment(payment) for payment in payments],
        "proof": serialize_proof(proof, order.status == "delivered") if proof else None,
    }


def _active_orders_for_driver(db: Session, driver_id: int) -> list[DeliveryOrder]:
    return db.scalars(
        select(DeliveryOrder)
        .options(joinedload(DeliveryOrder.customer), joinedload(DeliveryOrder.driver), joinedload(DeliveryOrder.payments), joinedload(DeliveryOrder.proofs))
        .where(DeliveryOrder.driver_id == driver_id, DeliveryOrder.status.in_(ACTIVE_STATUSES))
        .order_by(DeliveryOrder.stop_number.asc().nullslast(), DeliveryOrder.scheduled_at.asc(), DeliveryOrder.id.asc())
    ).unique().all()


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)
    a = math.sin(delta_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2) ** 2
    return radius * 2 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1 - a)))


def route_estimate(driver: Driver, orders: list[DeliveryOrder]) -> tuple[int, float]:
    distance = 0.0
    last_lat, last_lon = driver.latitude, driver.longitude
    for order in orders:
        distance += _haversine_km(last_lat, last_lon, order.latitude, order.longitude)
        last_lat, last_lon = order.latitude, order.longitude
    distance *= 1.35
    minutes = int(round((distance / 24.0) * 60 + len(orders) * 20))
    return minutes, round(distance, 1)


def _today_payments(db: Session, driver_id: int | None = None) -> list[Payment]:
    start, end, _ = today_range()
    query = select(Payment).where(Payment.created_at >= start, Payment.created_at < end)
    if driver_id is not None:
        query = query.where(Payment.driver_id == driver_id)
    return db.scalars(query).all()


def serialize_driver(db: Session, driver: Driver) -> dict:
    orders = _active_orders_for_driver(db, driver.id)
    estimated_minutes, _ = route_estimate(driver, orders)
    payments = _today_payments(db, driver.id)
    collected = sum(payment.amount for payment in payments)
    payout = int(round(collected * driver.payout_percent / 100))
    return {
        "id": driver.id,
        "name": driver.name,
        "phone": driver.phone,
        "vehicle": driver.vehicle,
        "capacityKg": driver.capacity_kg,
        "capacityM3": driver.capacity_m3,
        "maxStops": 12,
        "assignedWeightKg": round(sum(order.weight_kg for order in orders), 1),
        "assignedVolumeM3": round(sum(order.volume_m3 for order in orders), 2),
        "stopCount": len(orders),
        "status": "На линии" if driver.is_active else "Не на смене",
        "latitude": driver.latitude,
        "longitude": driver.longitude,
        "estimatedMinutes": estimated_minutes,
        "cashCollected": sum(payment.amount for payment in payments if payment.method == "cash"),
        "payout": payout,
    }


def serialize_activity(activity: Activity) -> dict:
    return {
        "id": activity.id,
        "action": activity.action,
        "details": activity.description,
        "actor": activity.actor_name,
        "createdAt": as_utc(activity.created_at),
    }


def _container_totals(
    db: Session,
    customer_id: int | None = None,
    service_profile: str | None = None,
) -> list[dict]:
    query = select(Customer).options(joinedload(Customer.movements), joinedload(Customer.orders))
    if customer_id is not None:
        query = query.where(Customer.id == customer_id)
    customers = db.scalars(query.order_by(Customer.name.asc())).unique().all()
    balances: list[dict] = []
    for customer in customers:
        movements = customer.movements
        if service_profile:
            movements = [
                movement
                for movement in movements
                if movement.order and movement.order.service_profile == service_profile
            ]
        if not movements:
            continue
        issued = sum(movement.issued for movement in movements)
        returned = sum(movement.returned for movement in movements)
        if issued == 0 and returned == 0:
            continue
        last_order = max(
            (movement.order for movement in movements if movement.order is not None),
            key=lambda order: order.created_at,
            default=None,
        )
        balances.append(
            {
                "customerId": customer.id,
                "customerName": customer.name,
                "phone": customer.phone,
                "issued": issued,
                "returned": returned,
                "debt": max(0, issued - returned),
                "lastOrderNumber": last_order.order_number if last_order else None,
            }
        )
    return balances


def serialize_settlement(db: Session, driver: Driver, payments: list[Payment], closed: ShiftSettlement | None) -> dict:
    cash = sum(item.amount for item in payments if item.method == "cash")
    sbp = sum(item.amount for item in payments if item.method == "sbp")
    terminal = sum(item.amount for item in payments if item.method == "terminal")
    payout = int(round((cash + sbp + terminal) * driver.payout_percent / 100))
    cash_due = max(0, cash - payout)
    return {
        "driverId": driver.id,
        "driverName": driver.name,
        "cashReceived": closed.actual_cash if closed else cash,
        "sbpReceived": closed.sbp_total if closed else sbp,
        "terminalReceived": closed.terminal_total if closed else terminal,
        "payout": closed.payout if closed else payout,
        "cashDue": closed.cash_due if closed else cash_due,
        "closed": bool(closed and closed.closed_at),
    }


def public_tracking_url(token: str) -> str:
    base = APP_BASE_PATH.rstrip("/")
    return f"{base}/track/{token}"


def create_order_record(
    db: Session,
    *,
    customer_name: str,
    customer_phone: str,
    district: str,
    address: str,
    cargo_type: str,
    weight_kg: float,
    volume_m3: float,
    total: int,
    time_window: str,
    scheduled_at: datetime | None,
    actor: str,
    latitude: float | None = None,
    longitude: float | None = None,
    floor: int = 1,
    has_elevator: bool = True,
    is_express: bool = False,
    comments: str | None = None,
    container_count: int = 0,
    service_profile: str = "farm",
    profile_details: dict | None = None,
) -> tuple[DeliveryOrder, str]:
    normalized_phone = "".join(char for char in customer_phone if char.isdigit() or char == "+")
    customer = db.scalar(select(Customer).where(Customer.phone == normalized_phone))
    if not customer:
        customer = Customer(name=customer_name.strip(), phone=normalized_phone)
        db.add(customer)
        db.flush()
    else:
        customer.name = customer_name.strip()

    center = DISTRICT_COORDINATES.get(district)
    if not center:
        raise HTTPException(status_code=400, detail="Неизвестный район доставки.")
    latitude = latitude if latitude is not None else center[0]
    longitude = longitude if longitude is not None else center[1]
    options = dict(profile_details or {})
    if service_profile == "flowers" and is_express:
        options["slaDeadlineAt"] = (utc_now() + timedelta(minutes=60)).isoformat()
    order = DeliveryOrder(
        order_number="pending",
        tracking_token_hash="pending",
        customer_id=customer.id,
        status="new",
        district=district,
        address=address.strip(),
        latitude=latitude,
        longitude=longitude,
        cargo_type=cargo_type,
        service_profile=service_profile,
        profile_details=options,
        weight_kg=weight_kg,
        volume_m3=volume_m3,
        floor=floor,
        has_elevator=has_elevator,
        is_express=is_express,
        total=total,
        time_window=time_window,
        scheduled_at=as_utc(scheduled_at) or utc_now() + timedelta(hours=1),
        comments=comments,
        containers_issued=container_count,
        containers_returned=0,
    )
    db.add(order)
    db.flush()
    order.order_number = f"OMSK-55{order.id:05d}"
    token = tracking_token_for(order.id)
    order.tracking_token_hash = tracking_token_hash(token)
    db.add(OrderEvent(order_id=order.id, status="new", note=None, actor_name=actor))
    if container_count:
        db.add(
            ContainerMovement(
                customer_id=customer.id,
                order_id=order.id,
                issued=container_count,
                returned=0,
                note="Оборотная тара по заказу",
                actor_name=actor,
            )
        )
    add_activity(db, actor, "Создан заказ", f"{order.order_number} · {district}", "order", order.id)
    return order, token


def load_order(db: Session, order_id: int) -> DeliveryOrder:
    order = db.scalar(
        select(DeliveryOrder)
        .options(
            joinedload(DeliveryOrder.customer),
            joinedload(DeliveryOrder.driver),
            joinedload(DeliveryOrder.payments),
            joinedload(DeliveryOrder.proofs),
        )
        .where(DeliveryOrder.id == order_id)
    )
    if not order:
        raise HTTPException(status_code=404, detail="Заказ не найден.")
    return order


def mask_address(address: str) -> str:
    import re

    safe = re.sub(r",?\s*(?:кв\.?|квартира|подъезд|под\.|код(?:\s+домофона)?)\s*[^,;]*", "", address, flags=re.IGNORECASE)
    return safe.strip(" ,;")


def get_public_tracking(db: Session, token: str) -> dict:
    if DEMO_ENABLED and token == "demo":
        order = db.scalar(
            select(DeliveryOrder)
            .options(joinedload(DeliveryOrder.customer), joinedload(DeliveryOrder.driver), joinedload(DeliveryOrder.proofs))
            .where(DeliveryOrder.status == "delivered")
            .order_by(DeliveryOrder.id.asc())
        )
    else:
        digest = tracking_token_hash(token)
        order = db.scalar(
            select(DeliveryOrder)
            .options(joinedload(DeliveryOrder.customer), joinedload(DeliveryOrder.driver), joinedload(DeliveryOrder.proofs))
            .where(DeliveryOrder.tracking_token_hash == digest)
        )
    if not order:
        raise HTTPException(status_code=404, detail="Ссылка отслеживания не найдена.")
    events = db.scalars(
        select(OrderEvent).where(OrderEvent.order_id == order.id).order_by(OrderEvent.created_at.asc(), OrderEvent.id.asc())
    ).all()
    proof = bool(order.proofs) and order.status == "delivered"
    return {
        "orderNumber": order.order_number,
        "status": order.status,
        "statusLabel": STATUS_LABELS.get(order.status, order.status),
        "createdAt": as_utc(order.created_at),
        "scheduledAt": as_utc(order.scheduled_at),
        "timeWindow": order.time_window,
        "district": order.district,
        "maskedAddress": mask_address(order.address),
        "courierName": order.driver.name if order.driver and order.status in ACTIVE_STATUSES | {"delivered"} else None,
        "courierPhone": order.driver.phone if order.driver and order.status in ACTIVE_STATUSES | {"delivered"} else None,
        "latitude": round(order.latitude, 3),
        "longitude": round(order.longitude, 3),
        "timeline": [serialize_event(event) for event in events],
        "proofUrl": f"/api/omskdelivery/public/track/{token}/proof" if proof else None,
    }


def is_sla_risk(order: DeliveryOrder, current_time: datetime | None = None) -> bool:
    if order.status in {"delivered", "cancelled", "returned"}:
        return False
    now = current_time or utc_now()
    if order.service_profile == "flowers" and order.is_express:
        raw_deadline = (order.profile_details or {}).get("slaDeadlineAt")
        deadline = None
        if isinstance(raw_deadline, str):
            try:
                deadline = as_utc(datetime.fromisoformat(raw_deadline.replace("Z", "+00:00")))
            except ValueError:
                deadline = None
        if deadline is None:
            created_at = as_utc(order.created_at)
            deadline = created_at + timedelta(minutes=60) if created_at else None
        return bool(deadline and deadline <= now + timedelta(minutes=15))
    scheduled = as_utc(order.scheduled_at)
    return bool(scheduled and scheduled <= now + timedelta(minutes=30))

