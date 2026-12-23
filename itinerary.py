"""Small, illustrative activity catalog. No live hours, routes or booking data."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
from catalog import lookup, ORIGIN, canonical_origin, origins

Pace = Literal["relaxed", "balanced"]
ACTIVITIES = {
    "GOA": ["Beach stroll around Panjim", "Old Goa heritage exploration", "Local food and market visit", "South Goa coastal exploration"],
    "GOKARNA": ["Town and temple area walk", "Beach exploration", "Coastal sunset and local cafes"],
    "PONDY": ["French Quarter walk", "Promenade", "Local cafes and cultural exploration"],
    "COORG": ["Coffee estate area", "Madikeri town", "Nature and scenic viewpoints"],
    "OOTY": ["Town and gardens", "Lake area", "Nilgiri scenic exploration"],
    "MANALI": ["Old Manali", "Local temple area", "Valley viewpoints", "Town market"],
    "HAMPI": ["Heritage precinct", "Temple and stone ruins", "Local village walk"],
    "JAIPUR": ["Old city and market", "Amber heritage area", "City Palace area"],
    "RISHIKESH": ["Riverside walk", "Town and ashram area", "Yoga or quiet leisure"],
    "DANDELI": ["Forest-area nature exploration", "Riverside leisure", "Guided nature walk if available"],
    "NAINITAL": ["Naini Lake area", "Mall Road walk", "Scenic viewpoints"],
    "MUSSOORIE": ["Mall Road walk", "Landour area exploration", "Scenic viewpoints"],
    "SHIMLA": ["Ridge and Mall Road", "Jakhoo area", "Heritage walk"],
    "UDAIPUR": ["Old city and lakefront", "City Palace area", "Local market"],
    "AGRA": ["Taj Mahal area", "Agra Fort area", "Local heritage walk"],
    "VARANASI": ["Ghat area walk", "Old city exploration", "Sarnath area"],
    "KOCHI": ["Fort Kochi heritage walk", "Mattancherry area", "Waterfront exploration"],
    "MUNNAR": ["Tea plantation area", "Nature viewpoints", "Town and local market"],
    "DARJEELING": ["Town market", "Tea garden area", "Scenic viewpoints"],
    "AMRITSAR": ["Golden Temple area", "Old city walk", "Local food exploration"],
}

class ItineraryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    place: str = Field(min_length=1,max_length=80)
    origin: str = Field(default=ORIGIN,min_length=1,max_length=80)
    nights: int = Field(ge=1,le=30,strict=True)
    pace: Pace = "balanced"

def build_itinerary(request: ItineraryRequest) -> dict:
    if canonical_origin(request.origin) is None:
        return {"error": "Unsupported starting city. Choose from: " + ", ".join(origins()) + "."}
    record = lookup(request.place, request.origin)
    if not record:
        return {"error":"Destination is not in the sample catalog."}
    activities=ACTIVITIES[record["place_id"]]
    days=[{"day":1,"morning":"Travel / arrival","afternoon":"Check in if available",
           "evening":"Rest and explore nearby"}]
    for i in range(1,request.nights):
        activity=activities[(i-1)%len(activities)] if i<=len(activities) else "Free day — choose an activity locally"
        days.append({"day":i+1,"morning":activity,"afternoon":"Rest / optional local exploration" if request.pace=="relaxed" else "Local food and flexible sightseeing",
                     "evening":"Leisure and preparation for the next day"})
    days.append({"day":request.nights+1,"morning":"Check out","afternoon":"Return travel","evening":"Arrival / rest (timing depends on transport)"})
    status = "Illustrative itinerary, not route-optimized. Verify hours, access, weather and travel time."
    if request.nights - 1 > len(activities):
        status += " The activity catalog covers only a few days; remaining days are flexible and need local planning."
    return {"destination":record["name"],"origin":record["origin"],"nights":request.nights,"pace":request.pace,
            "days":days,"data_status":status}
