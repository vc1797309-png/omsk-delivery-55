from sqlalchemy import inspect, text

from .database import engine


def ensure_profile_columns() -> None:
    """Additive startup migration for databases created before service profiles."""
    inspector = inspect(engine)
    if not inspector.has_table("od_orders"):
        return

    existing = {column["name"] for column in inspector.get_columns("od_orders")}
    with engine.begin() as connection:
        if "service_profile" not in existing:
            connection.execute(
                text(
                    "ALTER TABLE od_orders "
                    "ADD COLUMN service_profile VARCHAR(24) NOT NULL DEFAULT 'farm'"
                )
            )
        if "profile_details" not in existing:
            connection.execute(
                text(
                    "ALTER TABLE od_orders "
                    "ADD COLUMN profile_details JSON NOT NULL DEFAULT '{}'"
                )
            )
        connection.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_od_orders_service_profile "
                "ON od_orders (service_profile)"
            )
        )
