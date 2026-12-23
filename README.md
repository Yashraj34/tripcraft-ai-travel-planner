# TripCraft — AI Travel Planner

An AI-powered travel planning application that generates
personalized sample itineraries, calculates trip expenses,
and provides budget recommendations using LLM tool calling.

## Features

- Conversational AI using Groq and LangChain
- MCP server with four specialized travel tools
- Deterministic budget calculations
- Retrieval-Augmented Generation using Chroma and TF-IDF
- Conversation memory
- Input guardrails and output grounding
- Tool execution traces and structured logging
- Automated testing and evaluations
- Interactive Streamlit interface

## Tech Stack

Python | LangChain | Groq | MCP | ChromaDB |
SQLite | Scikit-learn | Streamlit | Pytest

## Architecture

```mermaid
flowchart TD
    A[Streamlit UI] --> B[Guardrails]
    B --> C[AI Agent]
    C <--> D[RAG Retrieval]
    C <--> E[MCP Server]
    E --> F[SQLite Catalog]
    E --> G[Budget Calculator]
    E --> H[Itinerary Planner]
    C --> I[Grounded Response]
    I --> A
```

## Verification Results

| Metric | Result |
|---|---|
| Automated tests | 64/64 passed |
| Code coverage | 78% |
| Evaluations | 45/45 passed |
| Live Groq evaluations | 3/3 passed |
| Median live AI latency | 2.79 seconds |

[Verification report](docs/VERIFICATION.md)

## Installation

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

The application supports a demo mode without an API key.
For AI mode, use `.env.example` to configure a private
`.env` file with your Groq credentials.

## Run Tests

```bash
python -m pytest -q
python eval.py
python eval.py --live --out live_eval_results.json
```

Live evaluations require a configured Groq API key.

## Limitations

- Uses illustrative travel data rather than live prices.
- Dense MiniLM retrieval remains unverified.
- Designed as a single-agent portfolio prototype.

## Future Improvements

- Live weather API integration
- Expanded evaluation datasets
- Semantic retrieval verification
- Improved deployment and monitoring

## Credits

Adapted from Scaler's Trip Buddy learning project,
with AI-assisted development and testing.


## Latest route upgrade

- 8 starting cities and 20 destinations.
- 160 supported route combinations.
- Improved UI and downloadable itinerary.
- 77/77 automated tests passed.
- 51/51 offline evaluations passed.
- All 5 live Groq cases passed across the initial run and isolated retries.
- Prices are synthetic estimates, not live market quotes.
