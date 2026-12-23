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
    # Recognise a supported direct route even without the word "from".
    direct = re.search(r"(" + CITY_PATTERN + r")\s+to\s+(" + PLACE_PATTERN + r")", query, re.I)
    if direct:
        fields["origin"] = canonical_origin(direct.group(1))
        fields["place"] = canonical_place(direct.group(2))
    counts = {}
    for field, units, maximum, minimum in (
        ("people", r"people|persons?|travell?ers?|guests?", 20, 1),
        ("adults", r"adults?", 20, 0),
        ("children", r"children|child|kids?", 20, 0),
        ("nights", r"nights?", 30, 1),
    ):
        matches = {_number(m.group(1)) for m in re.finditer(
            r"(?<![\w.])(" + COUNT + r")\s*[- ]?\s*(?:" + units + r")\b", query, re.I)}
        if len(matches) > 1 or any(n != int(n) or not minimum <= n <= maximum for n in matches):
            return fields, f"Please confirm {field}: choose a single whole number between {minimum} and {maximum}."
        if matches:
            counts[field] = int(next(iter(matches)))
    if "adults" in counts or "children" in counts:
        # Don't assume an unnumbered family category contains zero travellers.
        if (re.search(r"\b(?:children|child|kids?)\b", query, re.I) and "children" not in counts
            or re.search(r"\badults?\b", query, re.I) and "adults" not in counts):
            return fields, "Please confirm the number of adults and children, or give one total traveller count."
        total = counts.get("adults", 0) + counts.get("children", 0)
        if not 1 <= total <= 20 or ("people" in counts and counts["people"] != total):
            return fields, "Please confirm the total number of travellers (adults + children), between 1 and 20."
        counts["people"] = total
        fields["family"] = "children" in counts
    for field in ("people", "nights"):
        if field in counts:
            fields[field] = counts[field]

    # Only explicit budget/currency amounts, with nearby scope labels. Bare
    # multi-person budgets require confirmation; no silent per-person default.
    amounts = {"group_budget": set(), "budget_per_person": set(), "budget_unspecified": set()}
    budget_pattern = (
        r"(?:(?:\b(?:(?:total|group|combined|per\s+person)\s+)*budget\s*(?:of|is|:|=)?\s*"
        r"(?:per\s+person\s*|for\s+the\s+group\s*)?(?:INR\s*|Rs\.?\s*|₹\s*)?)|₹\s*|\bINR\s*|\bRs\.?\s*)" + AMOUNT
    )
    for match in re.finditer(budget_pattern, query, re.I):
        prefix = match.group().lower()
        after = query[match.end():match.end()+45]
        # Scope words must be adjacent to the amount; don't borrow another
        # amount's qualifier (e.g. "40k total, 10k each").
        group = bool(re.search(r"\b(?:total|group|combined)\s+(?:(?:total|group|combined)\s+)*budget\b|\bbudget\s+for\s+the\s+group\b", prefix)
                     or re.match(r"\s*(?:in\s+total|total\b|for\s+(?:the\s+group|everyone|all(?:\s+of\s+us)?|the\s+family)\b)", after, re.I))
        person = bool(re.search(r"\bbudget\s+per\s+person\b|\bper\s+person\s+budget\b", prefix) or re.match(r"\s*(?:per\s+(?:person|travell?er|head)|each)\b", after, re.I))
        if group and person:
            return fields, "Please confirm whether the budget is for the whole group or per person."
        key = "group_budget" if group else "budget_per_person" if person else "budget_unspecified"
        amounts[key].add(_number(match.group(1)))
    if any(len(values) > 1 or any(not 0 <= n <= 10_000_000 for n in values) for values in amounts.values()):
        return fields, "Please confirm a single valid INR budget (0 to 10,000,000)."
    for key, values in amounts.items():
        if values:
            fields[key] = next(iter(values))
    if "budget_unspecified" in fields and ("group_budget" in fields or "budget_per_person" in fields):
        return fields, "Please confirm one budget with its scope: total group budget or per person."
    return fields, None


def budget_scope_answer(query):
    """Recognise short clarifications like '3 nights, total budget'."""
    group = bool(re.search(r"\b(?:total|group|combined)\s+budget\b|\bfor\s+(?:everyone|the group|all of us|the family)\b|\bin total\b", query, re.I)
                 or re.fullmatch(r"\s*(?:total|group|whole group)\s*[.!]?\s*", query, re.I))
    person = bool(re.search(r"\bper person\b|\beach\b", query, re.I))
    return "group_budget" if group and not person else "budget_per_person" if person and not group else None


def resolve_budget(fields):
    """Normalise a group cap without silently assuming a budget scope."""
    if "budget_unspecified" in fields and fields.get("people") == 1:
        fields["budget_per_person"] = fields.pop("budget_unspecified")
    if "group_budget" not in fields or not fields.get("people"):
        return None
    equivalent = fields["group_budget"] / fields["people"]
    if "budget_per_person" in fields and abs(fields["budget_per_person"] - equivalent) > 0.005:
        return "Please confirm one consistent budget: total group budget or per person."
    fields["budget_per_person"] = equivalent
    return None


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
