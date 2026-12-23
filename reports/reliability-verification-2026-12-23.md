# TripCraft reliability release verification

Date: 23 December 2026. Tested in assistant Linux Python 3.12.16 environment, not on the deployed app or the user's Windows installation.

## Results

- Pytest: **114/114 passed**, 90.78 s with coverage; 88% measured in-process coverage (784 / 895 statements executed). Existing exclusions include MCP server subprocess, optional model download, and tests.
- Offline dataset-driven evaluation: **51/51 passed** (13 cost, 11 itinerary, 9 guardrail, 9 TF-IDF, 9 Chroma-TFIDF). See the adjacent JSON report.
- Independent original edge audit, repeated unchanged: **24 of 25 scenario groups passed**, including 576,000 combinations of routes, people, nights and budget boundaries checked against an independent integer-paise calculator, and 9,600 structural itinerary combinations. All 160 real SQLite route records were checked first; cached validated rows were used for the exhaustive calculations (not 576,000 separate MCP calls). Up to nine paise difference between exact group total and rounded per-person value times group size is expected from currency rounding.
- 10 of the 11 prior audit findings addressed. Remaining: limited long-trip activity catalog (30-night Goa plan has 25 flexible free days). UI discloses this limitation; no live activity planning claimed.
- Prior live evidence is historical, not current-release evidence: 54/56 initially, including 3/5 Groq cases with two rate-limit failures. Both failed cases subsequently passed individually. New release live Groq verification is pending.
- Fake models and mocked provider responses are used for controlled failure tests. No live Groq, MiniLM, Docker, GitHub CI or cloud rerun was completed for this revision in the assistant workspace.

## Changes

- Strict numeric validation in direct request models and real MCP server schemas.
- Small rule-based checks in request_constraints.py enforce recognizable explicit cities, people, nights and per-person budget against proposed LLM tool calls.
- Unsupported named route origins/destinations and recognized multi-route comparisons receive a clarification/error instead of silently choosing another route.
- Explicit monetary and daily activity requests are checked for missing tool results. No verified cost means no price prose for such requests. Partial success is labeled and useful tool results are retained.
- Groq transient errors: at most one retry; jitter and a bounded Retry-After delay, clear rate-limit feedback, count attempted model invocations. Long Retry-After waits are deferred to the user. Request deadline remains bounded.
- Budget UI clarifies remaining funds and recommends adjusting nights/destination when over budget, without changing the estimate or inventing price tiers.
- Shared deployment hides developer mode unless explicitly enabled. This is a deployment flag, not user authentication.
- Live evaluation scoring additionally checks people, nights and budget when expected.

## Important limitations

The agent's deterministic checks cover common English request forms, not arbitrary language, multilingual requests or all possible prompt injections. Use the structured form for exact trip inputs. Only one route at a time is supported by the current chat flow. The sample catalog and fares are synthetic, not live quotes; no weather, live booking or pricing provider was added. MiniLM is not required. If a provider is unavailable, the deterministic planner remains usable.

## Reproduce locally

From the project folder with virtual environment active:

```powershell
python -m pytest -q --junitxml=pytest-results.xml --cov=. --cov-report=term-missing --cov-report=xml --cov-config=.coveragerc
python eval.py --out offline_eval_results.json
python eval.py --live --out live_eval_results.json
python -m streamlit run app.py
```

Run the optional live suite only with a private valid GROQ_API_KEY. If it is rate limited, preserve that result and retest after the provider's wait window; do not describe a targeted retest as an all-pass initial run. Review staged files carefully and confirm .env is ignored. Keep the shared ENABLE_DEVELOPER_MODE false/unset. After pushing, check Actions and smoke-test the deployed app before sharing with beta users.

## Windows verification — 23 December 2026

- Pytest: 114/114 passed in 60.42 seconds.
- Initial evaluation: 54/56 passed.
- Both failed live cases passed on individual retests.
- All 5 live cases verified across initial run and retests.
- Deployment verification pending.

