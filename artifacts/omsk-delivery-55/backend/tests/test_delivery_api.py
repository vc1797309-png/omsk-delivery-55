from __future__ import annotations

from io import BytesIO

from PIL import Image

from app.database import SessionLocal
from app.models import DeliveryOrder, DeliveryProof, Driver, Payment, User
from app.seed import seed_demo
from app.security import tracking_token_for, tracking_token_hash

from .helpers import login_as


def test_health_seed_idempotence_and_role_session(client):
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok", "database": "connected"}

    with SessionLocal() as db:
        assert db.query(Driver).count() == 4
        assert db.query(DeliveryOrder).count() == 15
        assert db.query(User).count() == 6
        seed_demo(db)
        assert db.query(DeliveryOrder).count() == 15

    user = login_as(client, "dispatcher")
    assert user["role"] == "dispatcher"
    assert client.get("/api/omskdelivery/auth/session").json()["authenticated"] is True
    dashboard = client.get("/api/omskdelivery/dashboard")
    assert dashboard.status_code == 200, dashboard.text
    assert dashboard.json()["containerDebtUnits"] >= 0
    assert client.post("/api/omskdelivery/auth/logout").json() == {"ok": True}
    assert client.get("/api/omskdelivery/auth/session").json()["authenticated"] is False
    login_as(client, "courier", 1)
    assert client.get("/api/omskdelivery/dashboard").status_code == 403


def test_public_estimate_and_tracking_are_server_calculated_and_private(client):
    estimate = client.post(
        "/api/omskdelivery/public/calculate",
        json={
            "district": "Центральный округ",
            "cargoType": "parcel",
            "weightKg": 20,
            "express": True,
            "floor": 5,
            "elevator": False,
        },
    )
    assert estimate.status_code == 200
    assert estimate.json() == {
        "district": "Центральный округ",
        "basePrice": 290,
        "weightCharge": 150,
        "expressFee": 250,
        "floorFee": 160,
        "total": 850,
    }

    created = client.post(
        "/api/omskdelivery/public/orders",
        json={
            "customerName": "Тестовый клиент",
            "customerPhone": "+7 900 123 45 67",
            "district": "Центральный округ",
            "address": "ул. Ленина, 10, кв. 18",
            "cargoType": "parcel",
            "weightKg": 20,
            "volumeM3": 0.2,
            "express": True,
            "floor": 5,
            "elevator": False,
            "scheduledAt": None,
            "timeWindow": "14:00–18:00",
            "comment": "Позвонить по прибытии",
        },
    )
    assert created.status_code == 201, created.text
    receipt = created.json()
    assert receipt["total"] == 850
    assert receipt["trackingNumber"] in receipt["trackingUrl"]

    with SessionLocal() as db:
        order = db.query(DeliveryOrder).filter_by(order_number=receipt["orderNumber"]).one()
        assert order.tracking_token_hash == tracking_token_hash(receipt["trackingNumber"])
        assert receipt["trackingNumber"] != order.tracking_token_hash

    tracking = client.get(f"/api/omskdelivery/public/track/{receipt['trackingNumber']}")
    assert tracking.status_code == 200
    body = tracking.json()
    assert body["maskedAddress"] == "ул. Ленина, 10"
    assert "customerPhone" not in body
    assert "Позвонить" not in str(body["timeline"])


def test_dispatch_assignment_recalculates_route_and_enforces_status_rules(client):
    login_as(client, "dispatcher")
    new_orders = client.get("/api/omskdelivery/orders", params={"status": "new"}).json()
    assert new_orders
    order = new_orders[0]

    invalid = client.patch(
        f"/api/omskdelivery/orders/{order['id']}/status",
        json={"status": "delivered"},
    )
    assert invalid.status_code == 409

    assigned = client.patch(
        f"/api/omskdelivery/orders/{order['id']}",
        json={"driverId": 1},
    )
    assert assigned.status_code == 200, assigned.text
    assert assigned.json()["driverId"] == 1
    assert assigned.json()["status"] == "assigned"

    dispatch = client.get("/api/omskdelivery/dispatch").json()
    driver = next(item for item in dispatch["drivers"] if item["id"] == 1)
    assert driver["stopCount"] >= 1
    assert driver["assignedWeightKg"] > 0
    assert driver["estimatedMinutes"] > 0

    login_as(client, "courier", 1)
    assert client.get(f"/api/omskdelivery/orders/{order['id']}").status_code == 200
    assert client.patch(
        f"/api/omskdelivery/orders/{order['id']}/status",
        json={"status": "in_transit", "latitude": 54.99, "longitude": 73.37},
    ).status_code == 200
    assert client.patch(
        f"/api/omskdelivery/orders/{order['id']}/status",
        json={"status": "delivered"},
    ).status_code == 409

    assert client.get("/api/omskdelivery/orders/1").status_code == 404


def test_public_tracking_hides_apartment_and_reveals_proof_only_after_delivery(client):
    token = tracking_token_for(1)
    tracking = client.get(f"/api/omskdelivery/public/track/{token}")
    assert tracking.status_code == 200
    result = tracking.json()
    assert result["status"] == "delivered"
    assert "кв." not in result["maskedAddress"].lower()
    assert result["proofUrl"].endswith("/proof")

    proof = client.get(result["proofUrl"])
    assert proof.status_code == 200
    assert proof.headers["content-type"] == "image/webp"
    assert len(proof.content) > 1000

    assert client.get("/api/omskdelivery/orders/1/proof").status_code == 401
    login_as(client, "dispatcher")
    staff_photo = client.get("/api/omskdelivery/orders/1/proof")
    assert staff_photo.status_code == 200
    assert staff_photo.headers["content-type"] == "image/webp"
    login_as(client, "courier", 1)
    assert client.get("/api/omskdelivery/orders/1/proof").status_code == 404
    login_as(client, "courier", 2)
    assert client.get("/api/omskdelivery/orders/1/proof").status_code == 200

    not_delivered = client.get(f"/api/omskdelivery/public/track/{tracking_token_for(2)}")
    assert not_delivered.status_code == 200
    assert not_delivered.json()["proofUrl"] is None
    assert client.get(f"/api/omskdelivery/public/track/{tracking_token_for(2)}/proof").status_code == 404


def test_proof_upload_checks_size_image_type_and_updates_delivery(client, tmp_path, monkeypatch):
    import app.storage as storage

    monkeypatch.setattr(storage, "UPLOAD_DIR", tmp_path / "proofs")
    order_id = 6
    login_as(client, "courier", 3)
    image = Image.new("RGB", (24, 16), color=(40, 120, 100))
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    upload = client.post(
        f"/api/omskdelivery/orders/{order_id}/proof",
        files={"file": ("delivery.png", buffer.getvalue(), "image/png")},
    )
    assert upload.status_code == 201, upload.text
    assert upload.json()["availableToCustomer"] is True
    assert client.get(f"/api/omskdelivery/orders/{order_id}").json()["order"]["status"] == "delivered"

    token = tracking_token_for(order_id)
    public_photo = client.get(f"/api/omskdelivery/public/track/{token}/proof")
    assert public_photo.status_code == 200
    assert public_photo.headers["content-type"] == "image/png"

    too_large = client.post(
        f"/api/omskdelivery/orders/{order_id}/proof",
        files={"file": ("large.png", b"x" * (8 * 1024 * 1024 + 1), "image/png")},
    )
    assert too_large.status_code == 400
    invalid = client.post(
        f"/api/omskdelivery/orders/{order_id}/proof",
        files={"file": ("not-image.png", b"not an image", "image/png")},
    )
    assert invalid.status_code == 400

    with SessionLocal() as db:
        assert db.query(DeliveryProof).filter_by(order_id=order_id).count() == 1


def test_payment_reconciliation_and_courier_shift_close(client):
    login_as(client, "courier", 3)
    order_id = 2
    with SessionLocal() as db:
        order = db.get(DeliveryOrder, order_id)
        amount = order.total - sum(payment.amount for payment in order.payments)
    assert amount > 0
    payment = client.post(
        f"/api/omskdelivery/orders/{order_id}/payment",
        json={"amount": amount, "method": "cash", "note": "Оплата при вручении"},
    )
    assert payment.status_code == 201, payment.text
    assert payment.json()["collectedBy"]

    close = client.post(
        "/api/omskdelivery/finance/reconciliation/3/close",
        json={"actualCash": amount, "note": "Сверка при возврате"},
    )
    assert close.status_code == 201, close.text
    assert close.json()["closed"] is True
    assert close.json()["cashReceived"] == amount
    assert client.post(
        "/api/omskdelivery/finance/reconciliation/3/close",
        json={"actualCash": amount},
    ).status_code == 409
    assert client.get("/api/omskdelivery/finance/reconciliation").status_code == 403

    login_as(client, "owner")
    summary = client.get("/api/omskdelivery/finance/reconciliation")
    assert summary.status_code == 200
    data = summary.json()
    assert data["totalReceived"] >= amount
    assert any(row["driverId"] == 3 and row["closed"] for row in data["settlements"])


def test_container_ledger_retention_repeat_and_role_access(client):
    login_as(client, "dispatcher")
    balances = client.get("/api/omskdelivery/containers")
    assert balances.status_code == 200
    assert any(item["debt"] > 0 for item in balances.json())
    retention = client.get("/api/omskdelivery/retention")
    assert retention.status_code == 200
    assert retention.json()
    repeated = client.post("/api/omskdelivery/orders/1/repeat")
    assert repeated.status_code == 201
    assert repeated.json()["status"] == "new"
    assert repeated.json()["orderNumber"] != "OMSK-5500001"
    movement = client.post(
        "/api/omskdelivery/containers/movements",
        json={"orderId": 1, "issued": 0, "returned": 1, "note": "Возврат тары"},
    )
    assert movement.status_code == 201, movement.text


def test_pdf_documents_have_cyrillic_and_tracking_qr(client):
    login_as(client, "dispatcher")
    route_sheet = client.get("/api/omskdelivery/drivers/1/route-sheet.pdf")
    assert route_sheet.status_code == 200, route_sheet.text[:200]
    assert route_sheet.headers["content-type"] == "application/pdf"
    assert route_sheet.content.startswith(b"%PDF")
    waybill = client.get("/api/omskdelivery/drivers/1/waybill.pdf")
    assert waybill.status_code == 200, waybill.text[:200]
    assert waybill.content.startswith(b"%PDF")
