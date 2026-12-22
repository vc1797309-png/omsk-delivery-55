from __future__ import annotations

from typing import Any


SERVICE_PROFILES: dict[str, dict[str, Any]] = {
    "farm": {
        "title": "Корма и фермерские продукты",
        "accent": "#059669",
        "factor": 1.0,
        "weight_factor": 1.0,
        "express_fee": 250,
        "floor_factor": 1.0,
        "cargo_types": ["pet_food", "farm_box"],
        "windows": ["09:00–12:00", "12:00–16:00", "16:00–20:00"],
    },
    "meals": {
        "title": "Рационы, обеды и кейтеринг",
        "accent": "#EA580C",
        "factor": 1.12,
        "weight_factor": 1.15,
        "express_fee": 350,
        "floor_factor": 1.0,
        "cargo_types": ["meal", "catering"],
        "windows": ["06:00–09:00", "09:00–12:00", "12:00–15:00"],
    },
    "flowers": {
        "title": "Цветы, подарки и экспресс",
        "accent": "#BE123C",
        "factor": 1.35,
        "weight_factor": 1.0,
        "express_fee": 600,
        "floor_factor": 1.0,
        "cargo_types": ["flowers", "gift"],
        "windows": ["В течение 60 минут", "10:00–14:00", "14:00–18:00"],
    },
    "cargo": {
        "title": "Мебель, техника и грузы",
        "accent": "#D97706",
        "factor": 1.55,
        "weight_factor": 1.35,
        "express_fee": 0,
        "floor_factor": 1.5,
        "cargo_types": ["furniture", "appliance", "pallet"],
        "windows": ["09:00–13:00", "13:00–17:00", "17:00–21:00"],
    },
}


def get_profile(profile: str) -> dict[str, Any]:
    return SERVICE_PROFILES.get(profile, SERVICE_PROFILES["farm"])


def subscription_discount(profile: str, details: dict[str, Any]) -> float:
    try:
        days = int(details.get("subscriptionDays", 0))
    except (TypeError, ValueError):
        return 0.0
    if profile == "farm":
        return 0.08 if days in {7, 14} else 0.0
    if profile == "meals":
        return {5: 0.05, 7: 0.08, 14: 0.12}.get(days, 0.0)
    return 0.0
