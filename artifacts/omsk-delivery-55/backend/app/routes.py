from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import httpx
from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, Response, UploadFile, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from .config import APP_BASE_PATH, DEMO_ENABLED
from .database import get_db
from .documents import create_route_sheet, create_waybill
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
from .profiles import SERVICE_PROFILES, get_profile
from .schemas import (
    CalculationInput,
    ContainerMovementInput,
    LoginInput,
    OrderInput,
    OrderStatus,
    OrderUpdate,
    PaymentInput,
    PublicOrderInput,
    ShiftCloseInput,
    StatusUpdate,
    ServiceProfile,
)
from .security import (
    current_session_user,
    require_demo_login,
    require_roles,
    require_user,
    serialize_user,
    tracking_token_for,
    tracking_token_hash,
)
from .services import (
    ACTIVE_STATUSES,
    DISTRICT_COORDINATES,
    OMS_TIMEZONE,
    STATUS_LABELS,
    _active_orders_for_driver,
    _container_totals,
    add_activity,
    as_utc,
    calculate_estimate,
    create_order_record,
    get_public_tracking,
    is_sla_risk,
    load_order,
    order_detail,
    public_tracking_url,
    route_estimate,
    serialize_activity,
    serialize_driver,
    serialize_order,
    serialize_payment,
    serialize_proof,
    serialize_settlement,
    today_range,
)
from .storage import (
    StorageConfigurationError,
    read_proof,
    save_proof,
    validate_image,
)

router = APIRouter(prefix="/api/omskdelivery")

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "new": {"assigned", "cancelled"},
    "assigned": {"new", "in_transit", "cancelled"},
    "in_transit": {"at_location", "returned"},
    "at_location": {"in_transit", "delivered", "no_answer", "returned"},
    "no_answer": {"assigned", "in_transit", "delivered", "returned", "cancelled"},
    "delivered": set(),
    "returned": set(),
    "cancelled": set(),
}


def _request_origin(request: Request) -> str:
    return str(request.base_url).rstrip("/")


def _require_order_access(user: User, order: DeliveryOrder, *, hide_for_courier: bool = False) -> None:
    if user.role == "courier" and order.driver_id != user.driver_id:
        code = status.HTTP_404_NOT_FOUND if hide_for_courier else status.HTTP_403_FORBIDDEN
        raise HTTPException(status_code=code, detail="Заказ не назначен этому курьеру.")


def _actor(user: User) -> str:
    return user.name


def _notify_new_order(order: DeliveryOrder) -> None:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        return
    text = (
        f"Новая заявка {order.order_number}\n"
        f"{order.district}, {order.address}\n"
        f"{order.customer.name}, {order.customer.phone}\n"
        f"Предварительная стоимость: {order.total} ₽"
    )
    try:
        response = httpx.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": text},
            timeout=5,
        )
        response.raise_for_status()
    except httpx.HTTPError:
        # Order persistence must not fail because an optional notification is unavailable.
        return


@router.get("/auth/session")
def get_session(request: Request, db: Session = Depends(get_db)):
    user = current_session_user(request, db)
    return {"authenticated": bool(user), "user": serialize_user(user) if user else None}


@router.post("/auth/login")
def login(payload: LoginInput, request: Request, db: Session = Depends(get_db)):
    require_demo_login(payload.password)
    query = select(User).where(User.role == payload.role, User.is_active.is_(True))
    if payload.role == "courier":
        if payload.driver_id is not None:
            query = query.where(User.driver_id == payload.driver_id)
        query = query.order_by(User.driver_id.asc())
    else:
        query = query.order_by(User.id.asc())
    user = db.scalar(query)
    if not user:
        raise HTTPException(status_code=401, detail="Для этой роли пока нет демо-учётной записи.")
    request.session.clear()
    request.session["od_user_id"] = user.id
    return {"authenticated": True, "user": serialize_user(user)}


@router.post("/auth/logout")
def logout(request: Request):
    request.session.clear()
    return {"ok": True}


@router.get("/public/summary")
def public_summary(db: Session = Depends(get_db)):
    districts = db.scalars(select(Tariff.district).where(Tariff.is_active.is_(True)).order_by(Tariff.id.asc())).all()
    base = APP_BASE_PATH.rstrip("/")
    return {
        "serviceName": "ОмскДоставка 55",
        "servicePhone": "+7 (3812) 22-55-55",
        "districts": districts,
        "cargoTypes": ["pet_food", "farm_box", "meal", "catering", "flowers", "gift", "furniture", "appliance", "pallet"],
        "deliveryWindows": ["10:00–14:00", "14:00–18:00", "18:00–22:00"],
        "serviceProfiles": [
            {"id": key, "title": value["title"], "accent": value["accent"]}
            for key, value in SERVICE_PROFILES.items()
        ],
        "heroImageUrl": f"{base}/images/delivery-hero.webp" if base else "/images/delivery-hero.webp",
    }


@router.get("/public/tariffs")
def public_tariffs(
    service_profile: ServiceProfile = Query(default="farm", alias="serviceProfile"),
    db: Session = Depends(get_db),
):
    profile = get_profile(service_profile)
    tariffs = db.scalars(select(Tariff).where(Tariff.is_active.is_(True)).order_by(Tariff.id.asc())).all()
    return [
        {
            "district": tariff.district,
            "basePrice": round(tariff.base_price * profile["factor"]),
            "includedWeightKg": tariff.included_weight_kg,
            "pricePerExtraKg": round(tariff.extra_kg_price * profile["weight_factor"]),
            "expressFee": profile["express_fee"],
            "floorFee": round(tariff.floor_fee * profile["floor_factor"]),
        }
        for tariff in tariffs
    ]


@router.post("/public/calculate")
def calculate(payload: CalculationInput, db: Session = Depends(get_db)):
    return calculate_estimate(
        db,
        payload.district,
        payload.weight_kg,
        payload.express,
        payload.floor,
        payload.elevator,
        payload.service_profile,
        payload.profile_details,
    )


@router.post("/public/orders", status_code=status.HTTP_201_CREATED)
def create_public_order(payload: PublicOrderInput, request: Request, db: Session = Depends(get_db)):
    estimate = calculate_estimate(
        db,
        payload.district,
        payload.weight_kg,
        payload.express,
        payload.floor,
        payload.elevator,
        payload.service_profile,
        payload.profile_details,
    )
    order, token = create_order_record(
        db,
        customer_name=payload.customer_name,
        customer_phone=payload.customer_phone,
        district=payload.district,
        address=payload.address,
        cargo_type=payload.cargo_type,
        weight_kg=payload.weight_kg,
        volume_m3=payload.volume_m3,
        total=int(estimate["total"]),
        time_window=payload.time_window,
        scheduled_at=payload.scheduled_at,
        actor="Клиент",
        floor=payload.floor,
        has_elevator=payload.elevator,
        is_express=payload.express,
        comments=payload.comment,
        service_profile=payload.service_profile,
        profile_details=payload.profile_details,
    )
    db.commit()
    order = load_order(db, order.id)
    _notify_new_order(order)
    return {
        "orderNumber": order.order_number,
        "trackingNumber": token,
        "trackingUrl": f"{_request_origin(request)}{public_tracking_url(token)}",
        "total": order.total,
        "timeWindow": order.time_window,
    }


@router.get("/public/track/{tracking_number}")
def public_tracking(tracking_number: str, db: Session = Depends(get_db)):
    if len(tracking_number) < 10 and not (DEMO_ENABLED and tracking_number == "demo"):
        raise HTTPException(status_code=404, detail="Ссылка отслеживания не найдена.")
    if len(tracking_number) > 100:
        raise HTTPException(status_code=404, detail="Ссылка отслеживания не найдена.")
    return get_public_tracking(db, tracking_number)


@router.get("/public/track/{tracking_number}/proof")
def public_proof(tracking_number: str, db: Session = Depends(get_db)):
    if len(tracking_number) < 10 and not (DEMO_ENABLED and tracking_number == "demo"):
        raise HTTPException(status_code=404, detail="Фото подтверждения не найдено.")
    if DEMO_ENABLED and tracking_number == "demo":
        order = db.scalar(
            select(DeliveryOrder)
            .options(joinedload(DeliveryOrder.proofs))
            .where(DeliveryOrder.status == "delivered")
            .order_by(DeliveryOrder.id.asc())
        )
    else:
        digest = tracking_token_hash(tracking_number)
        order = db.scalar(
            select(DeliveryOrder)
            .options(joinedload(DeliveryOrder.proofs))
            .where(DeliveryOrder.tracking_token_hash == digest)
        )
    if not order or order.status != "delivered":
        raise HTTPException(status_code=404, detail="Фото будет доступно после вручения.")
    proof = db.scalar(
        select(DeliveryProof)
        .where(DeliveryProof.order_id == order.id)
        .order_by(DeliveryProof.created_at.desc(), DeliveryProof.id.desc())
    )
    if not proof:
        raise HTTPException(status_code=404, detail="Фото подтверждения для этого заказа не загружено.")
    try:
        data, content_type = read_proof(proof.storage_backend, proof.storage_key)
    except (FileNotFoundError, StorageConfigurationError) as exc:
        raise HTTPException(status_code=503, detail="Фото временно недоступно.") from exc
    return Response(
        content=data,
        media_type=content_type,
        headers={"Cache-Control": "private, max-age=300", "X-Content-Type-Options": "nosniff"},
    )


@router.get("/dashboard")
def dashboard(
    request: Request,
    service_profile: ServiceProfile | None = Query(default=None, alias="serviceProfile"),
    db: Session = Depends(get_db),
):
    user = require_user(request, db)
    require_roles(user, "owner", "dispatcher")
    start, end, _ = today_range()
    orders_query = (
        select(DeliveryOrder)
        .options(joinedload(DeliveryOrder.customer), joinedload(DeliveryOrder.driver), joinedload(DeliveryOrder.payments), joinedload(DeliveryOrder.proofs))
        .where(DeliveryOrder.created_at >= start, DeliveryOrder.created_at < end)
    )
    if service_profile:
        orders_query = orders_query.where(DeliveryOrder.service_profile == service_profile)
    orders = db.scalars(orders_query).unique().all()
    delivered = [order for order in orders if order.status == "delivered"]
    delivered_events = [
        db.scalar(
            select(OrderEvent)
            .where(OrderEvent.order_id == order.id, OrderEvent.status == "delivered")
            .order_by(OrderEvent.created_at.desc())
        )
        for order in delivered
    ]
    on_time = sum(
        1
        for order, event in zip(delivered, delivered_events)
        if event and as_utc(event.created_at) <= (as_utc(order.scheduled_at) or as_utc(event.created_at)) + timedelta(minutes=30)
    )
    start, end, _ = today_range()
    payments_query = select(Payment).where(Payment.created_at >= start, Payment.created_at < end)
    if service_profile:
        payments_query = payments_query.join(DeliveryOrder).where(DeliveryOrder.service_profile == service_profile)
    payments = db.scalars(payments_query).all()
    cash_to_collect = sum(
        max(0, order.total - sum(payment.amount for payment in order.payments))
        for order in orders
        if order.driver_id and order.status in ACTIVE_STATUSES
    )
    container_debt = sum(
        item["debt"] for item in _container_totals(db, service_profile=service_profile)
    )
    recent = db.scalars(select(Activity).order_by(Activity.created_at.desc(), Activity.id.desc()).limit(8)).all()
    return {
        "ordersToday": len(orders),
        "activeOrders": sum(order.status in ACTIVE_STATUSES for order in orders),
        "deliveredToday": len(delivered),
        "onTimePercent": round(on_time * 100 / len(delivered)) if delivered else 100,
        "revenueToday": sum(payment.amount for payment in payments),
        "cashToCollect": cash_to_collect,
        "containerDebtUnits": max(0, container_debt),
        "slaRiskCount": sum(is_sla_risk(order) for order in orders),
        "recentActivities": [serialize_activity(item) for item in recent],
    }


@router.get("/dispatch")
def dispatch(
    request: Request,
    service_profile: ServiceProfile | None = Query(default=None, alias="serviceProfile"),
    db: Session = Depends(get_db),
):
    user = require_user(request, db)
    require_roles(user, "owner", "dispatcher")
    start, end, _ = today_range()
    query = (
        select(DeliveryOrder)
        .options(
            joinedload(DeliveryOrder.customer),
            joinedload(DeliveryOrder.driver),
            joinedload(DeliveryOrder.payments),
            joinedload(DeliveryOrder.proofs),
        )
        .where(DeliveryOrder.created_at >= start, DeliveryOrder.created_at < end, DeliveryOrder.status != "cancelled")
        .order_by(DeliveryOrder.scheduled_at.asc(), DeliveryOrder.id.asc())
    )
    if service_profile:
        query = query.where(DeliveryOrder.service_profile == service_profile)
    orders = db.scalars(query).unique().all()
    drivers = db.scalars(select(Driver).where(Driver.is_active.is_(True)).order_by(Driver.id.asc())).all()
    return {
        "orders": [serialize_order(order) for order in orders],
        "drivers": [serialize_driver(db, driver) for driver in drivers],
        "unassignedCount": sum(order.driver_id is None and order.status not in {"delivered", "cancelled"} for order in orders),
        "activeCount": sum(order.status in ACTIVE_STATUSES for order in orders),
        "mapLatitude": 54.9893,
        "mapLongitude": 73.3682,
    }


@router.get("/orders")
def list_orders(
    request: Request,
    status_filter: OrderStatus | None = Query(default=None, alias="status"),
    query_text: str | None = Query(default=None, alias="query", max_length=120),
    district: str | None = Query(default=None, max_length=80),
    service_profile: ServiceProfile | None = Query(default=None, alias="serviceProfile"),
    db: Session = Depends(get_db),
):
    user = require_user(request, db)
    statement = (
        select(DeliveryOrder)
        .options(
            joinedload(DeliveryOrder.customer),
            joinedload(DeliveryOrder.driver),
            joinedload(DeliveryOrder.payments),
            joinedload(DeliveryOrder.proofs),
        )
        .order_by(DeliveryOrder.created_at.desc(), DeliveryOrder.id.desc())
    )
    if user.role == "courier":
        statement = statement.where(DeliveryOrder.driver_id == user.driver_id)
    if status_filter:
        statement = statement.where(DeliveryOrder.status == status_filter)
    if district:
        statement = statement.where(DeliveryOrder.district == district)
    if service_profile:
        statement = statement.where(DeliveryOrder.service_profile == service_profile)
    orders = db.scalars(statement).unique().all()
    if query_text:
        needle = query_text.casefold()
        orders = [
            order
            for order in orders
            if needle
            in " ".join(
                [
                    order.order_number,
                    order.customer.name,
                    order.customer.phone,
                    order.address,
                    order.district,
                ]
            ).casefold()
        ]
    return [serialize_order(order) for order in orders]


@router.post("/orders", status_code=status.HTTP_201_CREATED)
def create_internal_order(payload: OrderInput, request: Request, db: Session = Depends(get_db)):
    user = require_user(request, db)
    require_roles(user, "owner", "dispatcher")
    order, _ = create_order_record(
        db,
        customer_name=payload.customer_name,
        customer_phone=payload.customer_phone,
        district=payload.district,
        address=payload.address,
        cargo_type=payload.cargo_type,
        weight_kg=payload.weight_kg,
        volume_m3=payload.volume_m3,
        total=payload.total,
        time_window=payload.time_window,
        scheduled_at=payload.scheduled_at,
        actor=_actor(user),
        latitude=payload.latitude,
        longitude=payload.longitude,
        floor=payload.floor,
        has_elevator=payload.elevator,
        is_express=payload.express,
        comments=payload.comment,
        service_profile=payload.service_profile,
        profile_details=payload.profile_details,
    )
    db.commit()
    return serialize_order(load_order(db, order.id))


@router.get("/orders/{order_id}")
def get_order(order_id: int, request: Request, db: Session = Depends(get_db)):
    user = require_user(request, db)
    order = load_order(db, order_id)
    _require_order_access(user, order, hide_for_courier=True)
    return order_detail(db, order)


@router.patch("/orders/{order_id}")
def update_order(order_id: int, payload: OrderUpdate, request: Request, db: Session = Depends(get_db)):
    user = require_user(request, db)
    require_roles(user, "owner", "dispatcher")
    order = load_order(db, order_id)
    updates = payload.model_dump(exclude_unset=True)
    old_driver_id = order.driver_id
    if "driver_id" in updates:
        new_driver_id = updates["driver_id"]
        if new_driver_id is not None:
            driver = db.get(Driver, new_driver_id)
            if not driver or not driver.is_active:
                raise HTTPException(status_code=404, detail="Курьер не найден или не на смене.")
            if order.status in {"delivered", "returned", "cancelled"}:
                raise HTTPException(status_code=409, detail="Завершённый заказ нельзя назначить заново.")
            order.driver_id = new_driver_id
            if order.status == "new":
                order.status = "assigned"
            if old_driver_id != new_driver_id and "stop_number" not in updates:
                active_orders = db.scalars(
                    select(DeliveryOrder.stop_number).where(
                        DeliveryOrder.driver_id == new_driver_id,
                        DeliveryOrder.id != order.id,
                        DeliveryOrder.status.in_(ACTIVE_STATUSES | {"new"}),
                    )
                ).all()
                order.stop_number = max((value or 0 for value in active_orders), default=0) + 1
        else:
            order.driver_id = None
            order.stop_number = None
            if order.status == "assigned":
                order.status = "new"
        if old_driver_id != order.driver_id:
            db.add(
                OrderEvent(
                    order_id=order.id,
                    status=order.status,
                    note="Изменено назначение курьера.",
                    actor_name=_actor(user),
                )
            )
            add_activity(db, _actor(user), "Обновлено назначение", order.order_number, "order", order.id)
    if "scheduled_at" in updates:
        order.scheduled_at = as_utc(updates["scheduled_at"]) or order.scheduled_at
    if updates.get("time_window"):
        order.time_window = updates["time_window"]
    if updates.get("stop_number") is not None:
        order.stop_number = updates["stop_number"]
    db.commit()
    return serialize_order(load_order(db, order.id))


@router.patch("/orders/{order_id}/status")
def update_order_status(
    order_id: int,
    payload: StatusUpdate,
    request: Request,
    db: Session = Depends(get_db),
):
    user = require_user(request, db)
    order = load_order(db, order_id)
    _require_order_access(user, order)
    if user.role == "courier" and order.driver_id != user.driver_id:
        raise HTTPException(status_code=403, detail="Заказ не назначен этому курьеру.")
    if payload.status != order.status and payload.status not in ALLOWED_TRANSITIONS[order.status]:
        raise HTTPException(
            status_code=409,
            detail=f"Нельзя изменить статус «{STATUS_LABELS.get(order.status, order.status)}» на «{STATUS_LABELS.get(payload.status, payload.status)}».",
        )
    if (
        payload.status == "delivered"
        and order.service_profile == "flowers"
        and not order.proofs
    ):
        raise HTTPException(
            status_code=409,
            detail="Для профиля «Цветы и подарки» сначала загрузите фото вручения.",
        )
    if payload.latitude is not None and payload.longitude is not None and order.driver:
        order.driver.latitude = payload.latitude
        order.driver.longitude = payload.longitude
    if order.status != payload.status:
        order.status = payload.status
        db.add(
            OrderEvent(
                order_id=order.id,
                status=payload.status,
                note=payload.note,
                actor_name=_actor(user),
            )
        )
        add_activity(
            db,
            _actor(user),
            "Статус заказа изменён",
            f"{order.order_number} · {STATUS_LABELS[payload.status]}",
            "order",
            order.id,
        )
    db.commit()
    return serialize_order(load_order(db, order.id))


@router.post("/orders/{order_id}/payment", status_code=status.HTTP_201_CREATED)
def record_payment(
    order_id: int,
    payload: PaymentInput,
    request: Request,
    db: Session = Depends(get_db),
):
    user = require_user(request, db)
    order = load_order(db, order_id)
    _require_order_access(user, order)
    paid = sum(payment.amount for payment in order.payments)
    if payload.amount > max(0, order.total - paid):
        raise HTTPException(status_code=400, detail="Сумма оплаты больше остатка по заказу.")
    payment = Payment(
        order_id=order.id,
        driver_id=order.driver_id,
        method=payload.method,
        amount=payload.amount,
        note=payload.note,
        collected_by=_actor(user),
    )
    db.add(payment)
    add_activity(
        db,
        _actor(user),
        "Принята оплата",
        f"{order.order_number} · {payload.amount} ₽ · {payload.method}",
        "payment",
        order.id,
    )
    db.commit()
    db.refresh(payment)
    return serialize_payment(payment)


@router.get("/orders/{order_id}/proof")
def staff_proof(order_id: int, request: Request, db: Session = Depends(get_db)):
    user = require_user(request, db)
    order = load_order(db, order_id)
    _require_order_access(user, order, hide_for_courier=True)
    proof = db.scalar(
        select(DeliveryProof)
        .where(DeliveryProof.order_id == order.id)
        .order_by(DeliveryProof.created_at.desc(), DeliveryProof.id.desc())
    )
    if not proof:
        raise HTTPException(status_code=404, detail="Фото подтверждения не загружено.")
    try:
        data, content_type = read_proof(proof.storage_backend, proof.storage_key)
    except (FileNotFoundError, StorageConfigurationError) as exc:
        raise HTTPException(status_code=503, detail="Фото временно недоступно.") from exc
    return Response(
        content=data,
        media_type=content_type,
        headers={"Cache-Control": "private, max-age=300", "X-Content-Type-Options": "nosniff"},
    )


@router.post("/orders/{order_id}/proof", status_code=status.HTTP_201_CREATED)
def upload_proof(
    order_id: int,
    request: Request,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    user = require_user(request, db)
    order = load_order(db, order_id)
    _require_order_access(user, order)
    require_roles(user, "owner", "dispatcher", "courier")
    if order.status not in {"at_location", "delivered"}:
        raise HTTPException(status_code=409, detail="Фото можно добавить у адреса или после вручения.")
    data = file.file.read(8 * 1024 * 1024 + 1)
    try:
        content_type = validate_image(data)
        storage_backend, storage_key = save_proof(data, content_type)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except StorageConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    proof = DeliveryProof(
        order_id=order.id,
        storage_backend=storage_backend,
        storage_key=storage_key,
        content_type=content_type,
        size_bytes=len(data),
    )
    db.add(proof)
    if order.status == "at_location":
        order.status = "delivered"
        db.add(
            OrderEvent(
                order_id=order.id,
                status="delivered",
                note="Вручение подтверждено фотографией.",
                actor_name=_actor(user),
            )
        )
    add_activity(db, _actor(user), "Загружено фото вручения", order.order_number, "proof", order.id)
    db.commit()
    db.refresh(proof)
    return serialize_proof(proof, order.status == "delivered")


@router.post("/orders/{order_id}/repeat", status_code=status.HTTP_201_CREATED)
def repeat_order(order_id: int, request: Request, db: Session = Depends(get_db)):
    user = require_user(request, db)
    require_roles(user, "owner", "dispatcher")
    previous = load_order(db, order_id)
    new_order, _ = create_order_record(
        db,
        customer_name=previous.customer.name,
        customer_phone=previous.customer.phone,
        district=previous.district,
        address=previous.address,
        cargo_type=previous.cargo_type,
        weight_kg=previous.weight_kg,
        volume_m3=previous.volume_m3,
        total=previous.total,
        time_window=previous.time_window,
        scheduled_at=datetime.now(timezone.utc) + timedelta(days=7),
        actor=_actor(user),
        latitude=previous.latitude,
        longitude=previous.longitude,
        floor=previous.floor,
        has_elevator=previous.has_elevator,
        is_express=previous.is_express,
        comments=previous.comments,
        service_profile=previous.service_profile,
        profile_details=previous.profile_details,
    )
    db.commit()
    return serialize_order(load_order(db, new_order.id))


@router.get("/courier/route")
def courier_route(request: Request, db: Session = Depends(get_db)):
    user = require_user(request, db)
    require_roles(user, "courier")
    if not user.driver_id:
        raise HTTPException(status_code=403, detail="К учётной записи не привязан курьер.")
    driver = db.get(Driver, user.driver_id)
    if not driver:
        raise HTTPException(status_code=404, detail="Курьер не найден.")
    orders = _active_orders_for_driver(db, driver.id)
    estimated_minutes, distance_km = route_estimate(driver, orders)
    stops = []
    for index, order in enumerate(orders, start=1):
        stops.append(
            {
                "orderId": order.id,
                "orderNumber": order.order_number,
                "customerName": order.customer.name,
                "address": order.address,
                "district": order.district,
                "cargoType": order.cargo_type,
                "serviceProfile": order.service_profile,
                "latitude": order.latitude,
                "longitude": order.longitude,
                "timeWindow": order.time_window,
                "status": order.status,
                "total": order.total,
                "weightKg": order.weight_kg,
                "volumeM3": order.volume_m3,
                "stopNumber": order.stop_number or index,
                "containersIssued": order.containers_issued,
                "containersReturned": order.containers_returned,
                "comment": order.comments,
            }
        )
    return {
        "driver": serialize_driver(db, driver),
        "stops": stops,
        "totalStops": len(stops),
        "estimatedMinutes": estimated_minutes,
        "estimatedDistanceKm": distance_km,
    }


@router.get("/finance/reconciliation")
def get_reconciliation(request: Request, db: Session = Depends(get_db)):
    user = require_user(request, db)
    require_roles(user, "owner")
    _, _, shift_date = today_range()
    drivers = db.scalars(select(Driver).where(Driver.is_active.is_(True)).order_by(Driver.name.asc())).all()
    settlements = {
        item.driver_id: item
        for item in db.scalars(
            select(ShiftSettlement).where(ShiftSettlement.shift_date == shift_date)
        ).all()
    }
    per_driver_payments = {
        driver.id: [
            payment
            for payment in db.scalars(select(Payment).where(Payment.driver_id == driver.id)).all()
            if (as_utc(payment.created_at) or datetime.min.replace(tzinfo=timezone.utc)).astimezone(OMS_TIMEZONE).date() == shift_date
        ]
        for driver in drivers
    }
    rows = [
        serialize_settlement(db, driver, per_driver_payments[driver.id], settlements.get(driver.id))
        for driver in drivers
    ]
    cash = sum(row["cashReceived"] for row in rows)
    sbp = sum(row["sbpReceived"] for row in rows)
    terminal = sum(row["terminalReceived"] for row in rows)
    payout = sum(row["payout"] for row in rows)
    return {
        "cashReceived": cash,
        "sbpReceived": sbp,
        "terminalReceived": terminal,
        "totalReceived": cash + sbp + terminal,
        "courierPayout": payout,
        "cashToCashbox": sum(row["cashDue"] for row in rows),
        "settlements": rows,
    }


@router.post("/finance/reconciliation/{driver_id}/close", status_code=status.HTTP_201_CREATED)
def close_shift(
    driver_id: int,
    payload: ShiftCloseInput,
    request: Request,
    db: Session = Depends(get_db),
):
    user = require_user(request, db)
    if user.role == "courier":
        if user.driver_id != driver_id:
            raise HTTPException(status_code=403, detail="Можно закрыть только собственную смену.")
    else:
        require_roles(user, "owner")
    driver = db.get(Driver, driver_id)
    if not driver:
        raise HTTPException(status_code=404, detail="Курьер не найден.")
    _, _, shift_date = today_range()
    existing = db.scalar(
        select(ShiftSettlement).where(
            ShiftSettlement.driver_id == driver_id,
            ShiftSettlement.shift_date == shift_date,
        )
    )
    if existing and existing.closed_at:
        raise HTTPException(status_code=409, detail="Смена этого курьера уже закрыта.")
    start, end, _ = today_range()
    payments = db.scalars(
        select(Payment).where(
            Payment.driver_id == driver_id,
            Payment.created_at >= start,
            Payment.created_at < end,
        )
    ).all()
    expected_cash = sum(payment.amount for payment in payments if payment.method == "cash")
    sbp = sum(payment.amount for payment in payments if payment.method == "sbp")
    terminal = sum(payment.amount for payment in payments if payment.method == "terminal")
    payout = int(round(sum(payment.amount for payment in payments) * driver.payout_percent / 100))
    settlement = existing or ShiftSettlement(driver_id=driver_id, shift_date=shift_date)
    settlement.expected_cash = expected_cash
    settlement.actual_cash = payload.actual_cash
    settlement.sbp_total = sbp
    settlement.terminal_total = terminal
    settlement.payout = payout
    settlement.cash_due = max(0, payload.actual_cash - payout)
    settlement.note = payload.note
    settlement.closed_by = user.name
    settlement.closed_at = datetime.now(timezone.utc)
    db.add(settlement)
    add_activity(
        db,
        user.name,
        "Закрыта смена курьера",
        f"{driver.name} · в кассу {settlement.cash_due} ₽",
        "settlement",
        driver.id,
    )
    db.commit()
    db.refresh(settlement)
    return serialize_settlement(db, driver, payments, settlement)


@router.get("/containers")
def get_containers(
    request: Request,
    service_profile: ServiceProfile | None = Query(default=None, alias="serviceProfile"),
    db: Session = Depends(get_db),
):
    user = require_user(request, db)
    require_roles(user, "owner", "dispatcher")
    return _container_totals(db, service_profile=service_profile)


@router.post("/containers/movements", status_code=status.HTTP_201_CREATED)
def create_container_movement(
    payload: ContainerMovementInput,
    request: Request,
    db: Session = Depends(get_db),
):
    user = require_user(request, db)
    require_roles(user, "owner", "dispatcher", "courier")
    order = load_order(db, payload.order_id)
    _require_order_access(user, order)
    if payload.issued == 0 and payload.returned == 0:
        raise HTTPException(status_code=400, detail="Укажите выданное или возвращённое количество.")
    current_balance = next(
        (item for item in _container_totals(db, order.customer_id) if item["customerId"] == order.customer_id),
        {"debt": 0},
    )
    if payload.returned > current_balance["debt"] + payload.issued:
        raise HTTPException(status_code=400, detail="Возврат превышает долг клиента по оборотной таре.")
    movement = ContainerMovement(
        customer_id=order.customer_id,
        order_id=order.id,
        issued=payload.issued,
        returned=payload.returned,
        note=payload.note,
        actor_name=user.name,
    )
    order.containers_issued += payload.issued
    order.containers_returned += payload.returned
    db.add(movement)
    add_activity(
        db,
        user.name,
        "Обновлён учёт тары",
        f"{order.order_number} · выдано {payload.issued}, возвращено {payload.returned}",
        "container",
        order.id,
    )
    db.commit()
    return next(
        item
        for item in _container_totals(db, order.customer_id)
        if item["customerId"] == order.customer_id
    )


@router.get("/retention")
def get_retention(request: Request, db: Session = Depends(get_db)):
    user = require_user(request, db)
    require_roles(user, "owner", "dispatcher")
    orders = db.scalars(
        select(DeliveryOrder)
        .options(joinedload(DeliveryOrder.customer))
        .where(DeliveryOrder.status == "delivered")
        .order_by(DeliveryOrder.created_at.desc(), DeliveryOrder.id.desc())
    ).unique().all()
    latest_by_customer: dict[int, DeliveryOrder] = {}
    for order in orders:
        latest_by_customer.setdefault(order.customer_id, order)
    balances = {item["customerId"]: item for item in _container_totals(db)}
    now_local = datetime.now(OMS_TIMEZONE)
    items = []
    for customer_id, order in latest_by_customer.items():
        ordered_at = as_utc(order.created_at)
        days = max(0, (now_local.date() - ordered_at.astimezone(OMS_TIMEZONE).date()).days)
        interval = {
            "water": 10,
            "perishable": 14,
            "parcel": 30,
            "mixed": 14,
            "pet_food": 14,
            "farm_box": 7,
            "meal": 7,
            "catering": 7,
            "flowers": 3,
            "gift": 30,
            "furniture": 180,
            "appliance": 180,
            "pallet": 60,
        }.get(order.cargo_type, 30)
        suggested = ordered_at.astimezone(OMS_TIMEZONE).date() + timedelta(days=interval)
        items.append(
            {
                "customerId": customer_id,
                "customerName": order.customer.name,
                "phone": order.customer.phone,
                "cargoType": order.cargo_type,
                "lastOrderAt": ordered_at,
                "daysSinceOrder": days,
                "suggestedNextDate": suggested,
                "outstandingContainers": balances.get(customer_id, {}).get("debt", 0),
                "lastOrderNumber": order.order_number,
            }
        )
    return sorted(items, key=lambda item: (item["suggestedNextDate"], item["daysSinceOrder"] * -1))


def _driver_orders(db: Session, driver_id: int) -> list[DeliveryOrder]:
    return db.scalars(
        select(DeliveryOrder)
        .options(joinedload(DeliveryOrder.customer))
        .where(DeliveryOrder.driver_id == driver_id, DeliveryOrder.status.in_(ACTIVE_STATUSES))
        .order_by(DeliveryOrder.stop_number.asc().nullslast(), DeliveryOrder.scheduled_at.asc(), DeliveryOrder.id.asc())
    ).unique().all()


def _require_document_access(request: Request, db: Session, driver_id: int) -> Driver:
    user = require_user(request, db)
    if user.role == "courier" and user.driver_id != driver_id:
        raise HTTPException(status_code=403, detail="Можно открыть только свой маршрут.")
    require_roles(user, "owner", "dispatcher", "courier")
    driver = db.get(Driver, driver_id)
    if not driver:
        raise HTTPException(status_code=404, detail="Курьер не найден.")
    return driver


def _tracking_url_for_order(request: Request, order: DeliveryOrder) -> str:
    token = tracking_token_for(order.id)
    return f"{_request_origin(request)}{public_tracking_url(token)}"


@router.get("/drivers/{driver_id}/route-sheet.pdf")
def route_sheet(driver_id: int, request: Request, db: Session = Depends(get_db)):
    driver = _require_document_access(request, db, driver_id)
    orders = _driver_orders(db, driver_id)
    try:
        pdf = create_route_sheet(driver, orders, lambda order: _tracking_url_for_order(request, order))
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="omsk-route-{driver.id}.pdf"'},
    )


@router.get("/drivers/{driver_id}/waybill.pdf")
def waybill(driver_id: int, request: Request, db: Session = Depends(get_db)):
    driver = _require_document_access(request, db, driver_id)
    orders = _driver_orders(db, driver_id)
    try:
        pdf = create_waybill(driver, orders, lambda order: _tracking_url_for_order(request, order))
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="omsk-waybill-{driver.id}.pdf"'},
    )
