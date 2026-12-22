from fastapi.testclient import TestClient


def login_as(client: TestClient, role: str, driver_id: int | None = None):
    response = client.post(
        "/api/omskdelivery/auth/login",
        json={"role": role, "password": "demo", "driverId": driver_id},
    )
    assert response.status_code == 200, response.text
    return response.json()["user"]
