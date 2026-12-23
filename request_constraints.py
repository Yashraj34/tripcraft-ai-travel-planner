"""Small, conservative checks for explicitly stated trip inputs.

This is not a general natural-language parser. Recognised fields constrain the
LLM's tool calls; unrecognised phrasing is still handled by the model. Use the
structured planner for exact controls.
"""
import re
from catalog import ORIGIN_ALIASES, DESTINATION_ALIASES, PLACES, origins, canonical_origin

CITY_NAMES = sorted(set(origins()) | set(ORIGIN_ALIASES), key=len, reverse=True)
PLACE_NAMES = sorted({row[1] for row in PLACES} | set(DESTINATION_ALIASES), key=len, reverse=True)
CITY_PATTERN = r"\b(?:" + "|".join(map(re.escape, CITY_NAMES)) + r")\b"
PLACE_PATTERN = r"\b(?:" + "|".join(map(re.escape, PLACE_NAMES)) + r")\b"
WORDS = {word: i for i, word in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}
COUNT = r"(?:-?\d+(?:\.\d+)?|" + "|".join(WORDS) + r")"
AMOUNT = r"(-?\d[\d,]*(?:\.\d+)?\s*[kK]?)"


def canonical_place(value):
    name = value.strip().casefold()
    return DESTINATION_ALIASES.get(name) or next(
        (row[1] for row in PLACES if name in (row[0].casefold(), row[1].casefold())), None)


def _number(value):
    value = value.strip().lower().replace(",", "")
    if value in WORDS:
        return WORDS[value]
    return float(value[:-1]) * 1000 if value.endswith("k") else float(value)


def explicit_constraints(query):
    """Return recognised fields or a user-facing clarification/error message."""
    fields = {}
    # Both 'from X to Y' and 'Goa trip from X for ...'. Stop at known clause boundaries.
    origin_clause = re.search(
        r"\bfrom\s+([A-Za-z][A-Za-z .'-]*?)(?=\s+(?:to|for|with|and|on|in|budget|departing|starting)\b|[,.;?!]|$)",
        query, re.I)
    if origin_clause:
        given = origin_clause.group(1).strip()
        origin = canonical_origin(given)
        if origin is None:
            return fields, "Unsupported starting city. Choose from: " + ", ".join(origins()) + "."
        fields["origin"] = origin
    # A clear multi-route question is not a completed single-trip request.
    cities = {canonical_origin(m.group()) for m in re.finditer(CITY_PATTERN, query, re.I)}
    places = {canonical_place(m.group()) for m in re.finditer(PLACE_PATTERN, query, re.I)}
    if len(cities) > 1 or len(places) > 1:
        return fields, "Please plan one origin and destination at a time. Use Trip planner for separate route estimates."
    if places:
        fields["place"] = next(iter(places))
    # A named destination in a direct route must be supported, even if the LLM
    # proposes a different valid destination. Do not interpret general 'to do' prose.
    route = re.search(
        r"\bfrom\s+[A-Za-z .'-]+?\s+to\s+([A-Za-z][A-Za-z .'-]*?)(?=\s+(?:for|with|and|on|in|budget)\b|[,.;?!]|$)",
        query, re.I)
    if route:
        destination = canonical_place(route.group(1))
        if destination is None:
            return fields, "Destination is not in the sample catalog. Choose one of the supported destinations."
        fields["place"] = destination
    for field, units, maximum in (
        ("people", r"people|persons?|travell?ers?|adults?|guests?", 20),
        ("nights", r"nights?", 30),
    ):
        matches = {_number(m.group(1)) for m in re.finditer(
            r"(?<![\w.])(" + COUNT + r")\s*[- ]?\s*(?:" + units + r")\b", query, re.I)}
        if len(matches) > 1 or any(n != int(n) or not 1 <= n <= maximum for n in matches):
            return fields, f"Please confirm {field}: choose a single whole number between 1 and {maximum}."
        if matches:
            fields[field] = int(next(iter(matches)))
    # Budget means INR per person. Don't silently treat an explicitly group-wide
    # budget as a per-person cap.
    if re.search(r"\b(?:group|total|combined)\s+budget\b|\bbudget\b.{0,50}\b(?:for everyone|for the group|for all of us|in total)\b", query, re.I):
        return fields, "Please enter the budget per person (not a group budget)."
    amounts = {_number(m.group(1)) for m in re.finditer(
        r"(?:\bbudget\s*(?:of|is|:|=)?\s*(?:INR\s*|Rs\.?\s*|₹\s*)?|₹\s*|\bINR\s*|\bRs\.?\s*)" + AMOUNT, query, re.I)}
    if len(amounts) > 1 or any(not 0 <= n <= 10_000_000 for n in amounts):
        return fields, "Please confirm a single INR budget per person between 0 and 10,000,000."
    if amounts:
        fields["budget_per_person"] = next(iter(amounts))
    return fields, None


def argument_conflict(args, fields):
    """Return a concise correction for a tool call that conflicts with the request."""
    for key, expected in fields.items():
        if key not in args:
            if key == "budget_per_person":
                return "Use the explicitly stated budget per person."
            continue  # e.g. itinerary tools do not accept a traveller count
        actual = args[key]
        if key == "origin":
            actual = canonical_origin(actual)
        elif key == "place":
            actual = canonical_place(actual)
        if actual != expected:
            return f"Tool {key} must match the explicitly requested value: {expected}."
    return None
