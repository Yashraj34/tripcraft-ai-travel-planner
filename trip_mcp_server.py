"""Read-only MCP tools adapted from Scaler Trip Buddy. Run via stdio client."""
import json
from typing import Annotated
from mcp.server.fastmcp import FastMCP
from pydantic import Field
from catalog import lookup, destinations, ORIGIN, canonical_origin, origins
from tools_core import compute, TripRequest
from itinerary import build_itinerary, ItineraryRequest, Pace

mcp = FastMCP("Travel Planner", log_level="WARNING")

@mcp.tool()
def db_lookup(place: Annotated[str, Field(min_length=1,max_length=80)],
              origin: Annotated[str, Field(min_length=1,max_length=80)] = ORIGIN) -> dict:
    """Look up illustrative destination, lodging and return fare for the selected origin."""
    if canonical_origin(origin) is None:
        return {"error": "Unsupported starting city. Choose from: " + ", ".join(origins()) + "."}
    r = lookup(place, origin)
    return {**r, "data_status": "Synthetic sample data, not live"} if r else {"error": "Unknown destination"}

@mcp.tool()
def list_destinations() -> list[dict]:
    """List the supported sample destinations."""
    return destinations()

@mcp.tool()
def compute_trip_cost(
    place: Annotated[str, Field(min_length=1,max_length=80)],
    people: Annotated[int, Field(ge=1,le=20,strict=True)],
    nights: Annotated[int, Field(ge=1,le=30,strict=True)],
    budget_per_person: Annotated[float | None, Field(ge=0,le=10_000_000,allow_inf_nan=False,strict=True)] = None,
    origin: Annotated[str, Field(min_length=1,max_length=80)] = ORIGIN
) -> dict:
    """Calculate per-person cost from the catalog; never supply invented price inputs.
    Budget is optional, in INR per person. Pass the user-selected starting city as origin. All costs are illustrative, not live."""
    return compute(TripRequest(place=place,origin=origin,people=people,nights=nights,budget_per_person=budget_per_person))

@mcp.tool()
def plan_itinerary(place: Annotated[str, Field(min_length=1,max_length=80)],
                   nights: Annotated[int, Field(ge=1,le=30,strict=True)], pace: Pace = "balanced",
                   origin: Annotated[str, Field(min_length=1,max_length=80)] = ORIGIN) -> dict:
    """Create a sample day-by-day itinerary. Not live opening hours or route planning."""
    return build_itinerary(ItineraryRequest(place=place,origin=origin,nights=nights,pace=pace))

@mcp.resource("trips://destinations", mime_type="application/json")
def destinations_resource() -> str:
    """Read sample destination catalog."""
    return json.dumps(destinations(), ensure_ascii=False)

@mcp.prompt()
def plan_trip(place: str, people: str, nights: str, budget_per_person: str, origin: str = ORIGIN) -> str:
    """Create a travel request."""
    return f"Estimate a trip from {origin} to {place} for {people} people, {nights} nights, INR {budget_per_person} per person."

if __name__ == "__main__":
    # stdout carries MCP messages. Never print diagnostic messages here.
    mcp.run(transport="stdio")
