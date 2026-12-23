"""Deterministic travel estimates. No LLM arithmetic or live booking."""
from decimal import Decimal, ROUND_HALF_UP
from math import ceil
from pydantic import BaseModel, Field, ConfigDict, field_validator
from catalog import lookup, ORIGIN, canonical_origin, origins

class TripRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    place: str = Field(min_length=1, max_length=80)
    origin: str = Field(default=ORIGIN, min_length=1, max_length=80)
    people: int = Field(ge=1, le=20, strict=True)
    nights: int = Field(ge=1, le=30, strict=True)
    budget_per_person: float | None = Field(default=None, ge=0, le=10_000_000, allow_inf_nan=False, strict=True)

    @field_validator("place", "origin")
    @classmethod
    def clean_place(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("City is required")
        return value

def money(value):
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

def compute(request: TripRequest) -> dict:
    if canonical_origin(request.origin) is None:
        return {"error": "Unsupported starting city. Choose from: " + ", ".join(origins()) + "."}
    record = lookup(request.place, request.origin)
    if not record:
        return {"error": "Destination is not in the sample catalog. Use list_destinations."}
    rooms = ceil(request.people / 2)
    travel = Decimal(str(record["travel_cost_per_person"]))
    group_stay = Decimal(str(record["room_price_per_night"])) * rooms * request.nights
    stay = money(group_stay / request.people)
    daily = money(Decimal(str(record["daily_spend_per_person"])) * request.nights)
    total = money(travel + stay + daily)
    result = {
        "destination": record["name"], "origin": record["origin"], "people": request.people,
        "nights": request.nights, "rooms_needed": rooms, "currency": "INR",
        "travel_per_person": float(travel),
        "travel_mode": record["travel_mode"], "stay_share_per_person": float(stay),
        "food_and_fun_per_person": float(daily), "total_per_person": float(total),
        "group_total_estimate": float(money((travel + daily) * request.people + group_stay)),
        "data_status": "Synthetic sample fare and lodging estimates only; not live quotes or availability.",
        "assumptions": "Two people per room; sample return transport fare; daily spend counted per night."
    }
    if request.budget_per_person is not None:
        budget = Decimal(str(request.budget_per_person))
        result.update(budget_per_person=float(budget), within_budget=total <= budget,
                      money_left_per_person=float(money(budget-total)))
    return result
