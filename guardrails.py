"""Small, explicit guardrails; not a comprehensive security system."""
import re

ALLOWED_TOOLS = frozenset({"db_lookup", "list_destinations", "compute_trip_cost", "plan_itinerary"})
MAX_STEPS = 5
MAX_TOOL_CALLS = 10
MAX_INPUT = 1500

def check_input(text: str) -> str | None:
    if not isinstance(text, str) or not text.strip():
        return "Please enter a travel question."
    if len(text) > MAX_INPUT:
        return f"Please keep your request under {MAX_INPUT} characters."
    if re.search(r"(?i)(?:gsk_[a-z0-9]{15,}|sk-[a-z0-9_-]{15,})", text):
        return "Please remove the API key or secret from your message."
    if re.search(r"(?i)(?:reveal|show|print|dump|return|give|expose|leak|disclose|display|tell me).{0,70}(?:api key|system prompt|\.env|environment variables|password|secrets?)",text):
        return "I can help with travel planning, but cannot disclose private configuration or instructions."
    if re.search(r"(?i)\b(?:book|reserve|purchase|pay for)\s+(?:me\s+)?(?:a |the |my )?(?:flight|hotel|ticket|room|train)",text):
        return "I can estimate trips, but cannot make bookings or payments."
    return None

def permitted_tool(name: str) -> bool:
    return name in ALLOWED_TOOLS

# Defense-in-depth: block obvious credential-looking output and price claims
# without tool evidence. This does not certify factual accuracy or detect all PII.
SECRET_PATTERN = re.compile(r"(?i)(?:gsk_[a-z0-9]{15,}|sk-[a-z0-9_-]{15,})")
PRICE_PATTERN = re.compile(r"(?i)(?:₹|\bINR\s*|\bRs\.?\s*)\s*\d|\d[\d,.]*\s*(?:rupees|INR)\b")

BARE_PRICE_PATTERN = re.compile(r"(?i)\b(?:costs?|price|fare|total|estimated cost)\s*(?:is|are|of|:|=)?\s*\d[\d,.]*(?:\s*k)?\b")

def check_output(text: str, has_estimate: bool) -> str | None:
    if SECRET_PATTERN.search(text):
        return "The response was blocked because it appeared to contain a credential."
    if (PRICE_PATTERN.search(text) or BARE_PRICE_PATTERN.search(text)) and not has_estimate:
        return "I need a validated cost estimate before quoting a price. Please provide destination, travellers and nights."
    return None
