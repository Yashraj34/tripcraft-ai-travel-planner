"""Read-only MCP tools adapted from Scaler Trip Buddy. Run via stdio client."""
import json
from typing import Annotated
from mcp.server.fastmcp import FastMCP
from pydantic import Field
from catalog import lookup, destinations, ORIGIN
from tools_core import compute, TripRequest
from itinerary import build_itinerary, ItineraryRequest, Pace

mcp = FastMCP("Travel Planner", log_level="WARNING")

@mcp.tool()
def db_lookup(place: Annotated[str, Field(min_length=1,max_length=80)]) -> dict:
    """Look up sample destination, lodging and estimated prices from Bengaluru."""
    r = lookup(place)
    return {**r, "origin": ORIGIN, "data_status": "Sample, not live"} if r else {"error": "Unknown destination"}

@mcp.tool()
def list_destinations() -> list[dict]:
    """List the supported sample destinations."""
    return destinations()

@mcp.tool()
def compute_trip_cost(
    place: Annotated[str, Field(min_length=1,max_length=80)],
    people: Annotated[int, Field(ge=1,le=20)],
    nights: Annotated[int, Field(ge=1,le=30)],
    budget_per_person: Annotated[float | None, Field(ge=0,le=10_000_000,allow_inf_nan=False)] = None
) -> dict:
    """Calculate per-person cost from the catalog; never supply invented price inputs.
    Budget is optional, in INR per person. All costs are illustrative, from Bengaluru."""
    return compute(TripRequest(place=place,people=people,nights=nights,budget_per_person=budget_per_person))

@mcp.tool()
def plan_itinerary(place: Annotated[str, Field(min_length=1,max_length=80)],
                   nights: Annotated[int, Field(ge=1,le=30)], pace: Pace = "balanced") -> dict:
    """Create a sample day-by-day itinerary. Not live opening hours or route planning."""
    return build_itinerary(ItineraryRequest(place=place,nights=nights,pace=pace))

@mcp.resource("trips://destinations", mime_type="application/json")
def destinations_resource() -> str:
    """Read sample destination catalog."""
    return json.dumps(destinations(), ensure_ascii=False)

@mcp.prompt()
def plan_trip(place: str, people: str, nights: str, budget_per_person: str) -> str:
    """Create a travel request."""
    return f"Estimate {place} for {people} people, {nights} nights, INR {budget_per_person} per person."

if __name__ == "__main__":
    # stdout carries MCP messages. Never print diagnostic messages here.
    mcp.run(transport="stdio")
