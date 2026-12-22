from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import (
    Activity,
    ContainerMovement,
    Customer,
    DeliveryOrder,
    DeliveryProof,
    Driver,
    OrderEvent,
    Payment,
    Tariff,
    User,
)
from .profiles import SERVICE_PROFILES, get_profile
from .security import tracking_token_for, tracking_token_hash

DISTRICTS = [
    ("Центральный округ", 54.9893, 73.3682, 290),
    ("Ленинский округ", 54.9232, 73.3877, 330),
    ("Октябрьский округ", 54.9851, 73.4080, 310),
    ("Советский округ", 55.0374, 73.2871, 340),
    ("Кировский округ", 54.9664, 73.2428, 350),
]

CUSTOMER_NAMES = [
    "Александра Климова",
    "Михаил Соколов",
    "Елена Павлова",
    "Ирина Громова",
    "Дмитрий Волков",
    "Мария Васильева",
    "Николай Петров",
    "Анна Морозова",
    "Сергей Кузнецов",
    "Ольга Никитина",
    "Артём Фёдоров",
    "Светлана Попова",
    "Максим Лебедев",
    "Татьяна Сидорова",
    "Павел Егоров",
]

STATUS_BY_INDEX = [
    "delivered",
    "in_transit",
    "assigned",
    "new",
    "delivered",
    "at_location",
    "no_answer",
    "in_transit",
    "new",
    "assigned",
    "delivered",
    "new",
    "assigned",
    "delivered",
    "new",
]

STREETS = [
    ("ул. Ленина", "12"),
    ("ул. Масленникова", "44"),
    ("просп. Карла Маркса", "18"),
    ("ул. Красный Путь", "68"),
    ("ул. Лукашевича", "10"),
    ("ул. Богдана Хмельницкого", "214"),
    ("ул. 10 лет Октября", "113"),
    ("ул. Герцена", "32"),
]


def seed_demo(db: Session) -> None:
    if db.scalar(select(User.id).limit(1)):
        return

    tariffs = [
        Tariff(district=name, base_price=price, included_weight_kg=15, extra_kg_price=30, express_fee=250, floor_fee=40)
        for name, _, _, price in DISTRICTS
    ]
    db.add_all(tariffs)
    db.flush()

    driver_data = [
        ("Алексей Миронов", "+7 900 000 01 01", "Лада Ларгус · А123ВС", 180, 2.4, 20, 54.990, 73.368),
        ("Екатерина Крылова", "+7 900 000 01 02", "Volkswagen Caddy · В456КТ", 150, 1.8, 22, 54.970, 73.315),
        ("Илья Сафонов", "+7 900 000 01 03", "Газель Next · С789МН", 800, 10.0, 18, 55.020, 73.395),
        ("Дарья Орлова", "+7 900 000 01 04", "Renault Dokker · Е234ОР", 160, 2.0, 20, 54.946, 73.280),
    ]
    drivers = [
        Driver(
            name=name,
            phone=phone,
            vehicle=vehicle,
            capacity_kg=capacity,
            capacity_m3=volume,
            payout_percent=payout,
            latitude=latitude,
            longitude=longitude,
        )
        for name, phone, vehicle, capacity, volume, payout, latitude, longitude in driver_data
    ]
    db.add_all(drivers)
    db.flush()

    users = [
        User(name="Владелец службы", email="owner@omskdelivery.local", phone="+7 900 000 00 01", role="owner"),
        User(name="Диспетчер смены", email="dispatch@omskdelivery.local", phone="+7 900 000 00 02", role="dispatcher"),
    ]
    users.extend(
        User(
            name=driver.name,
            email=f"courier{index + 1}@omskdelivery.local",
            phone=driver.phone,
            role="courier",
            driver_id=driver.id,
        )
        for index, driver in enumerate(drivers)
    )
    db.add_all(users)
    db.flush()

    customers: list[Customer] = []
    now = datetime.now(timezone.utc)
    statuses = STATUS_BY_INDEX

    for index, customer_name in enumerate(CUSTOMER_NAMES):
        district, base_lat, base_lon, base_price = DISTRICTS[index % len(DISTRICTS)]
        street, house = STREETS[index % len(STREETS)]
        customer = Customer(name=customer_name, phone=f"+790000010{index + 1:02d}")
        db.add(customer)
        db.flush()
        customers.append(customer)

        status = statuses[index]
        driver = None if status == "new" or index == 3 else drivers[(index + 1) % len(drivers)]
        profile_id = list(SERVICE_PROFILES)[index % len(SERVICE_PROFILES)]
        profile = get_profile(profile_id)
        cargo_type = profile["cargo_types"][index % len(profile["cargo_types"])]
        weight = 12.0 + (index % 4) * 4.5 if profile_id == "cargo" else 2.5 + (index % 5) * 3.2
        volume = round(max(0.03, weight / (50 if profile_id == "cargo" else 70)), 2)
        time_window = profile["windows"][index % len(profile["windows"])]
        scheduled_at = now + timedelta(minutes=(index - 6) * 28)
        floor = index % 8 + 1
        has_elevator = index % 4 != 0
        express = profile_id == "flowers" or index % 6 == 0
        details = {
            "subscriptionDays": 7 if profile_id == "farm" and index % 2 == 0 else (
                [5, 7, 14][index % 3] if profile_id == "meals" else 0
            ),
            "temperatureControlled": profile_id == "farm",
            "contactless": profile_id == "farm",
            "returnBag": profile_id == "meals",
            "giftMessage": "С любовью!" if profile_id == "flowers" else "",
            "manualCarry": profile_id == "cargo" and not has_elevator,
        }
        if profile_id == "flowers":
            details["slaDeadlineAt"] = (now + timedelta(minutes=60)).isoformat()
        total = round(base_price * profile["factor"]) + math.ceil(
            max(0, weight - 15) * 30 * profile["weight_factor"]
        ) + (profile["express_fee"] if express else 0)
        if not has_elevator:
            total += round(max(0, floor - 1) * 40 * profile["floor_factor"])
        order = DeliveryOrder(
            order_number="pending",
            tracking_token_hash="pending",
            customer_id=customer.id,
            driver_id=driver.id if driver else None,
            status=status,
            district=district,
            address=f"{street}, {house}, кв. {index + 1}",
            latitude=round(base_lat + ((index % 3) - 1) * 0.003, 6),
            longitude=round(base_lon + ((index % 4) - 1.5) * 0.003, 6),
            cargo_type=cargo_type,
            service_profile=profile_id,
            profile_details=details,
            weight_kg=weight,
            volume_m3=volume,
            floor=floor,
            has_elevator=has_elevator,
            is_express=express,
            total=total,
            time_window=time_window,
            scheduled_at=scheduled_at,
            stop_number=(index % 5) + 1 if driver else None,
            comments="Курьеру позвонить по прибытии." if index % 4 == 0 else None,
            containers_issued=1 if index < 8 else 0,
            containers_returned=1 if 4 <= index < 8 else 0,
        )
        db.add(order)
        db.flush()
        order.order_number = f"OMSK-55{order.id:05d}"
        order.tracking_token_hash = tracking_token_hash(tracking_token_for(order.id))

        if status in {"delivered", "in_transit", "at_location"}:
            db.add(
                OrderEvent(
                    order_id=order.id,
                    status="new",
                    actor_name="Система",
                    created_at=scheduled_at - timedelta(hours=2),
                )
            )
            if driver:
                db.add(
                    OrderEvent(
                        order_id=order.id,
                        status="assigned",
                        actor_name="Диспетчер смены",
                        created_at=scheduled_at - timedelta(hours=1),
                    )
                )
            if status in {"in_transit", "at_location", "delivered"}:
                db.add(
                    OrderEvent(
                        order_id=order.id,
                        status="in_transit",
                        actor_name=driver.name if driver else "Курьер",
                        created_at=scheduled_at - timedelta(minutes=30),
                    )
                )
            if status == "at_location":
                db.add(
                    OrderEvent(
                        order_id=order.id,
                        status="at_location",
                        actor_name=driver.name if driver else "Курьер",
                        created_at=scheduled_at - timedelta(minutes=5),
                    )
                )
            if status == "delivered":
                db.add(
                    OrderEvent(
                        order_id=order.id,
                        status="delivered",
                        actor_name=driver.name if driver else "Курьер",
                        created_at=scheduled_at + timedelta(minutes=15),
                    )
                )
                payment_method = ["cash", "sbp", "terminal"][index % 3]
                db.add(
                    Payment(
                        order_id=order.id,
                        driver_id=driver.id if driver else None,
                        method=payment_method,
                        amount=total,
                        note=None,
                        collected_by=driver.name if driver else "Демо-система",
                        created_at=scheduled_at + timedelta(minutes=15),
                    )
                )
        else:
            db.add(
                OrderEvent(
                    order_id=order.id,
                    status=status,
                    actor_name="Диспетчер смены",
                    created_at=now - timedelta(minutes=index * 11),
                )
            )

        if status == "delivered" and (index == 0 or profile_id == "flowers"):
            db.add(
                DeliveryProof(
                    order_id=order.id,
                    storage_backend="static",
                    storage_key="images/profile-flowers.webp" if profile_id == "flowers" else "images/pod-sample.webp",
                    content_type="image/webp",
                    size_bytes=110_000,
                    created_at=scheduled_at + timedelta(minutes=16),
                )
            )

        if order.containers_issued or order.containers_returned:
            db.add(
                ContainerMovement(
                    customer_id=customer.id,
                    order_id=order.id,
                    issued=order.containers_issued,
                    returned=order.containers_returned,
                    note="Демо-учёт оборотной тары",
                    actor_name="Демо-система",
                    created_at=scheduled_at,
                )
            )

        if index % 3 == 0:
            db.add(
                Activity(
                    actor_name=driver.name if driver else "Диспетчер смены",
                    action="Обновлён заказ",
                    entity_type="order",
                    entity_id=order.id,
                    description=f"{order.order_number} · {district}",
                    created_at=scheduled_at,
                )
            )

    db.add_all(
        [
            Activity(
                actor_name="Диспетчер смены",
                action="Смена открыта",
                entity_type="shift",
                description="На линии 4 курьера, загружено 15 синтетических заказов.",
                created_at=now - timedelta(hours=2),
            ),
            Activity(
                actor_name="Система",
                action="Маршруты рассчитаны",
                entity_type="dispatch",
                description="Время пути указано приблизительно по координатам районов Омска.",
                created_at=now - timedelta(minutes=35),
            ),
        ]
    )
    db.commit()
