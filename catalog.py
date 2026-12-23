"""SQLite sample catalog and illustrative origin-destination fares, not live quotes.
Original ten destinations adapted from Scaler Trip Buddy lesson 10.
"""
import sqlite3
from contextlib import closing

ORIGIN = "Bengaluru"  # Backward-compatible default, not a fixed starting point.
ORIGINS = (
    "Bengaluru", "Delhi NCR", "Mumbai", "Chennai",
    "Hyderabad", "Pune", "Kolkata", "Lucknow",
)
ORIGIN_ALIASES = {
    "bangalore": "Bengaluru",
    "delhi": "Delhi NCR", "dehli": "Delhi NCR", "new delhi": "Delhi NCR", "ncr": "Delhi NCR",
    "noida": "Delhi NCR", "gurgaon": "Delhi NCR", "gurugram": "Delhi NCR",
    "bombay": "Mumbai", "madras": "Chennai", "calcutta": "Kolkata",
}

# Existing sample destination values are preserved. New values are synthetic
# planning assumptions, not researched hotel rates or provider quotations.
# ID, name, type, state, suggested months, sample stay, room/night, daily/person
PLACES = (
    ("GOA", "Goa", "Beach", "Goa", "Nov–Feb", "Sea Breeze Guesthouse", 3000, 1500),
    ("GOKARNA", "Gokarna", "Beach", "Karnataka", "Oct–Mar", "Om Beach Huts", 1800, 900),
    ("PONDY", "Pondicherry", "Beach", "Puducherry", "Oct–Mar", "French Quarter Homestay", 2500, 1200),
    ("COORG", "Coorg", "Hills", "Karnataka", "Oct–Jun", "Coffee Estate Cottage", 2800, 1100),
    ("OOTY", "Ooty", "Hills", "Tamil Nadu", "Mar–Jun", "Nilgiri View Lodge", 2200, 1000),
    ("MANALI", "Manali", "Hills", "Himachal Pradesh", "Mar–Jun", "Old Manali Cafe Stay", 2500, 1300),
    ("HAMPI", "Hampi", "Heritage", "Karnataka", "Oct–Feb", "Boulder View Guesthouse", 1500, 800),
    ("JAIPUR", "Jaipur", "Heritage", "Rajasthan", "Oct–Mar", "Pink City Haveli", 2400, 1200),
    ("RISHIKESH", "Rishikesh", "Adventure", "Uttarakhand", "Oct–Jun", "Ganga Riverside Camp", 1600, 1400),
    ("DANDELI", "Dandeli", "Adventure", "Karnataka", "Oct–May", "Jungle River Camp", 2000, 1600),
    ("NAINITAL", "Nainital", "Hills", "Uttarakhand", "Mar–Jun", "Sample guesthouse", 2400, 1100),
    ("MUSSOORIE", "Mussoorie", "Hills", "Uttarakhand", "Mar–Jun", "Sample guesthouse", 2300, 1100),
    ("SHIMLA", "Shimla", "Hills", "Himachal Pradesh", "Mar–Jun", "Sample guesthouse", 2600, 1300),
    ("UDAIPUR", "Udaipur", "Heritage", "Rajasthan", "Oct–Mar", "Sample guesthouse", 2600, 1200),
    ("AGRA", "Agra", "Heritage", "Uttar Pradesh", "Oct–Mar", "Sample guesthouse", 2000, 1000),
    ("VARANASI", "Varanasi", "Heritage", "Uttar Pradesh", "Oct–Mar", "Sample guesthouse", 2100, 1000),
    ("KOCHI", "Kochi", "Heritage", "Kerala", "Oct–Mar", "Sample guesthouse", 2500, 1200),
    ("MUNNAR", "Munnar", "Hills", "Kerala", "Sep–Mar", "Sample guesthouse", 2700, 1100),
    ("DARJEELING", "Darjeeling", "Hills", "West Bengal", "Mar–May", "Sample guesthouse", 2500, 1200),
    ("AMRITSAR", "Amritsar", "Heritage", "Punjab", "Oct–Mar", "Sample guesthouse", 2200, 1000),
)

# Illustrative *round-trip per person* fares in INR. Each row follows PLACES
# order, including all 20 destinations. These are deliberately sample data,
# not scraped fares, distance-derived predictions, or current ticket prices.
# Legacy Bengaluru fares for the original ten destinations are unchanged.
SAMPLE_FARES = {
    #                 GOA  GOK  POND COORG OOTY MANALI HAMPI JAIP RISH DAND  NAIN MUSS SHIM UDAI AGRA VARA KOCHI MUNN DARJ AMRI
    "Bengaluru":     (2800,1200,1400,1000,1000,9000, 900,7500,8500,1100, 8500,8500,9000,7000,7000,7500,1400,1800,9500,8500),
    "Delhi NCR":     (6500,7000,7500,7500,7500,1800,6500,1200,1200,6500, 1800,1600,1600,2200, 900,1800,8000,8500,5500,1400),
    "Mumbai":        (1800,2200,4500,4000,4000,6500,2500,2800,6000,2000, 6200,6200,6500,2200,3500,4500,3000,3500,6500,5500),
    "Chennai":       (2600,2800, 600,2000,1800,9000,1600,7500,8500,2800, 8500,8500,9000,7000,7000,7500,1400,2000,8500,8500),
    "Hyderabad":     (2200,2300,2400,2400,2400,7500,1400,5500,7000,2200, 7200,7200,7500,5500,5500,5500,2200,2600,7500,7000),
    "Pune":          (1800,2000,4000,3500,3500,6500,2000,3000,6000,1800, 6200,6200,6500,2400,3500,4500,3000,3500,6500,5500),
    "Kolkata":       (7000,7500,6500,7500,7500,7500,7000,3800,5500,7000, 5500,5800,6500,5000,3000,1400,7500,8000,1800,6000),
    "Lucknow":       (5500,6500,6500,7000,7000,3500,6500,2000,2400,6500, 2100,2800,3000,2800,1400, 900,7500,8000,4000,2800),
}
LEGACY_MODES = {
    "GOA": "Overnight train", "GOKARNA": "Overnight bus", "PONDY": "Bus",
    "COORG": "Bus", "OOTY": "Bus", "MANALI": "Flight + bus",
    "HAMPI": "Overnight train", "JAIPUR": "Flight", "RISHIKESH": "Flight + cab",
    "DANDELI": "Bus",
}
DESTINATION_ALIASES = {"puducherry": "Pondicherry"}


def origins():
    return list(ORIGINS)


def canonical_origin(origin):
    name = origin.strip().casefold()
    return ORIGIN_ALIASES.get(name) or next((city for city in ORIGINS if city.casefold() == name), None)


def connect():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript("""
    CREATE TABLE places (
        place_id TEXT PRIMARY KEY, name TEXT NOT NULL, trip_type TEXT,
        state TEXT, best_months TEXT
    );
    CREATE TABLE stays (
        place_id TEXT PRIMARY KEY, stay_name TEXT, room_price_per_night REAL NOT NULL CHECK(room_price_per_night >= 0),
        FOREIGN KEY (place_id) REFERENCES places(place_id)
    );
    CREATE TABLE costs (
        place_id TEXT PRIMARY KEY, daily_spend_per_person REAL NOT NULL CHECK(daily_spend_per_person >= 0),
        FOREIGN KEY (place_id) REFERENCES places(place_id)
    );
    CREATE TABLE origins (name TEXT PRIMARY KEY);
    CREATE TABLE routes (
        origin TEXT NOT NULL, place_id TEXT NOT NULL, travel_mode TEXT NOT NULL,
        travel_cost_per_person REAL NOT NULL CHECK(travel_cost_per_person >= 0),
        PRIMARY KEY(origin, place_id),
        FOREIGN KEY(origin) REFERENCES origins(name),
        FOREIGN KEY(place_id) REFERENCES places(place_id)
    );
    """)
    conn.executemany("INSERT INTO places VALUES (?,?,?,?,?)", [row[:5] for row in PLACES])
    conn.executemany("INSERT INTO stays VALUES (?,?,?)", [(row[0], row[5], row[6]) for row in PLACES])
    conn.executemany("INSERT INTO costs VALUES (?,?)", [(row[0], row[7]) for row in PLACES])
    conn.executemany("INSERT INTO origins VALUES (?)", [(city,) for city in ORIGINS])
    conn.executemany("INSERT INTO routes VALUES (?,?,?,?)", [
        (city, row[0], LEGACY_MODES.get(row[0], "Sample return transport") if city == ORIGIN else "Sample return transport", fare)
        for city in ORIGINS for row, fare in zip(PLACES, SAMPLE_FARES[city], strict=True)
    ])
    conn.commit()
    return conn


def lookup(place, origin=ORIGIN):
    origin = canonical_origin(origin)
    if origin is None:
        return None
    place = DESTINATION_ALIASES.get(place.strip().casefold(), place.strip())
    with closing(connect()) as conn:
        row = conn.execute("""SELECT p.*, s.stay_name, s.room_price_per_night,
            r.origin, r.travel_mode, r.travel_cost_per_person, c.daily_spend_per_person
            FROM places p JOIN stays s USING(place_id) JOIN costs c USING(place_id)
            JOIN routes r USING(place_id)
            WHERE r.origin=? AND (UPPER(p.place_id)=UPPER(?) OR UPPER(p.name)=UPPER(?))""",
            (origin, place, place)).fetchone()
        return dict(row) if row else None


def destinations():
    with closing(connect()) as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM places ORDER BY name")]
