# Verification Report

Date: 23 December 2026
Environment: Windows, Python 3.11.9

## Test Results

| Metric | Result |
|---|---|
| Pytest | 64/64 passed |
| Code coverage | 78% |
| Evaluations | 45/45 passed |
| Live Groq evaluations | 3/3 passed |
| Median live AI latency | 2.79 seconds |

## Verified Functionality

- Streamlit interface
- MCP tool execution
- Budget calculations and itinerary generation
- Groq LLM integration
- Chroma + TF-IDF retrieval
- Conversation memory and guardrails
- Grounded financial responses
- Itinerary completion checks

## Known Limitations

- Travel prices and itineraries use sample data.
- MiniLM semantic retrieval remains unverified due
  to Windows application-control restrictions.
- GitHub CI and public deployment remain pending.
- Evaluation results are based on curated test cases.

## Evidence

[Evaluation report](../reports/live-eval-2026-12-23.json)