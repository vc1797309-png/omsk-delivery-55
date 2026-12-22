from sqlalchemy import create_engine, inspect, text

from app import migrations


def test_profile_migration_adds_defaults_to_existing_orders(tmp_path, monkeypatch):
    legacy_engine = create_engine(f"sqlite:///{tmp_path / 'legacy.sqlite'}")
    with legacy_engine.begin() as connection:
        connection.execute(
            text(
                "CREATE TABLE od_orders "
                "(id INTEGER PRIMARY KEY, order_number VARCHAR(32) NOT NULL)"
            )
        )
    monkeypatch.setattr(migrations, "engine", legacy_engine)

    migrations.ensure_profile_columns()

    columns = {column["name"] for column in inspect(legacy_engine).get_columns("od_orders")}
    assert {"service_profile", "profile_details"} <= columns
    with legacy_engine.begin() as connection:
        connection.execute(
            text("INSERT INTO od_orders (id, order_number) VALUES (1, 'legacy')")
        )
        row = connection.execute(
            text("SELECT service_profile, profile_details FROM od_orders WHERE id = 1")
        ).one()
    assert row.service_profile == "farm"
    assert row.profile_details == "{}"
    assert "ix_od_orders_service_profile" in {
        index["name"] for index in inspect(legacy_engine).get_indexes("od_orders")
    }
    legacy_engine.dispose()
