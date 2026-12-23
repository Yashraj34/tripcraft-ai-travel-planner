"""Route coverage and regression checks for selectable origins."""
from catalog import destinations, origins, lookup
from tools_core import TripRequest, compute
from itinerary import ItineraryRequest, build_itinerary


def test_every_sample_route_has_cost_and_itinerary():
    assert len(origins()) == 8
    assert len(destinations()) == 20
    for origin in origins():
        for place in destinations():
            d = lookup(place["name"], origin)
            assert d and d["origin"] == origin and d["travel_cost_per_person"] > 0
            price = compute(TripRequest(place=place["name"], origin=origin, people=2, nights=3))
            plan = build_itinerary(ItineraryRequest(place=place["name"], origin=origin, nights=3))
            assert price["origin"] == plan["origin"] == origin
            assert price["destination"] == plan["destination"] == place["name"]
            assert len(plan["days"]) == 4


def test_origin_changes_transport_only():
    common = {"place": "Goa", "people": 4, "nights": 3, "budget_per_person": 12000}
    bengaluru = compute(TripRequest(**common))
    delhi = compute(TripRequest(**common, origin="Delhi"))
    mumbai = compute(TripRequest(**common, origin="Mumbai"))
    assert delhi["origin"] == "Delhi NCR"
    assert [bengaluru["total_per_person"], delhi["total_per_person"], mumbai["total_per_person"]] == [11800,15500,10800]
    for k in ("stay_share_per_person", "food_and_fun_per_person", "rooms_needed"):
        assert bengaluru[k] == delhi[k] == mumbai[k]
    assert bengaluru["within_budget"] and mumbai["within_budget"] and not delhi["within_budget"]


def test_unsupported_origin_has_no_cost_or_plan():
    assert "Unsupported starting city" in compute(TripRequest(place="Goa", origin="Paris", people=2, nights=3))["error"]
    assert "Unsupported starting city" in build_itinerary(ItineraryRequest(place="Goa", origin="Paris", nights=3))["error"]
    assert lookup("Goa", "' OR 1=1 --") is None
    assert lookup("Puducherry", "Noida")["origin"] == "Delhi NCR"
