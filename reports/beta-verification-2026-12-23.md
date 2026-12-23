# TripCraft final beta reliability release

Date: 23 December 2026. Scope: fix the family-trip input problem found in the deployed beta. No new external service, dependency, authentication flow, or live price source was added.

## Issue and reproduction

A beta tester asked about two adults and two children travelling from Delhi to Amritsar on a budget of 40,000, with no specified duration or budget scope. The deployed release rejected the request rather than making up a cost. The original input and a fully specified family-count variant were reproduced in the hosted app; a version using a single total of four travellers, 3 nights and 10,000 per person returned the expected sample cost. The input validator previously interpreted multiple count expressions as conflicting, did not recognize the common typo Dehli and did not provide a persistent clarification flow. The original query also left nights and budget scope unspecified.

## Resolution

- `catalog.py`: add Dehli as a narrow alias of Delhi NCR; no fares changed.
- `request_constraints.py`: recognise direct supported routes, sum explicit adult and child counts, validate an explicit combined count, identify total and per-person budget scopes, and reject contradictory totals/invalid values.
- `agent.py`: clarify required missing fields before model/tool work; store structured pending fields with the last assistant reply. A fresh route clears that state. Once a family/group/clarified cost request is complete, use the existing validated MCP cost path directly, and call the itinerary tool if explicitly requested. Other complete requests retain the LangChain/Groq tool loop.
- `app.py`: keep clarification state session-only and display/export verified group budget and remaining funds. No prompts or emails added to server logs. Structured metadata now includes reason codes for missing details, invalid inputs, conflicting budget, rate limit, provider failure, timeout and structured requests.
- `tests/test_family_budget.py`, `tests/test_ui.py`: regression tests for family counts, invalid/missing values, incremental clarification, corrected budget, new route isolation, exact group accounting and UI state. Existing tests of model orchestration now explicitly provide the fields they require, rather than depending on silent LLM assumptions.
- `eval.py`, `evals/cases.json`: six deterministic beta cases exercise the real MCP cost/itinerary path or expected clarification; no real LLM calls are needed for these cases. Do not equate these pass rates with model accuracy.

## Expected full conversation

User: 2 adult and 2 children wan to travvel dehli to amritsar with budget 40000

Assistant: I have 4 travellers. How many nights will you stay? Is the budget for the whole group or per person?

User: 3 nights, total budget

Verified sample estimate: Delhi NCR → Amritsar, 4 travellers, 3 nights, 2 rooms. INR 1,400 transport, 3,300 stay share, 3,000 food/activities per person. INR 7,700 per person, 30,800 group cost, 40,000 group budget, 9,200 remaining. The child-specific rate is not modelled; all four people use the same sample rates. No live booking or availability.

## Verification

Assistant Linux Python 3.12.16 workspace (not the user's Windows installation or current hosted release):
- Full initial pytest run: **131/133 passed**, two failures in `test_demo_estimate` and `test_uneven_split_exact_group_budget`. Both returned a dependency ExceptionGroup before executing a tool, while the offline eval was also running. Exact underlying cause was not established. The new real-MCP Streamlit clarification test passed.
- Isolated retest of both initial failures and two final focused tests (require corrected conflicting budget; accept explicit per-person budget prefix): **4/4 passed**. All 135 distinct collected tests passed across the two runs, not in a single clean final run. The two new tests and small final validation/diagnostic refinements were checked in the targeted retest.
- Initial offline evaluation: **56/57 passed** (5/6 clarification, all 51 previous offline cases). The failed exact group-budget-boundary case returned a dependency error before tool execution; the same scenario passed the isolated pytest retest. The entire eval has not yet been rerun after this retest.
- Source artifacts: adjacent initial JUnit XML, targeted retest JUnit XML and initial offline evaluation JSON. The initial coverage reading was 86% but reflects the initial run, not a clean final-release coverage measurement.
- No new real Groq, MiniLM, GitHub CI or deployed verification was performed for this patch. Verify local pytest and the full offline suite again before pushing; retest the original prompt and a normal Groq chat after deployment.

## Deployment handoff and limitations

Apply this patch over the previous reliability release at the repository root; do not overwrite local secrets or Git history. It does not replace README, existing reports or private interview notes. Run `python -m pytest -q` and `python eval.py --out offline_eval_results.json` before committing. After pushing, verify CI and test the above conversation plus a normal Groq chat on Streamlit. Keep developer mode off for users. A small common-English parser is not an unrestricted multilingual or age-based travel-pricing engine. The deterministic branch avoids LLM calls only for recognised complete cost requests after clarification, explicit family counts or explicit group budgets; the rest retain the existing agent. The app has no persistent query storage or raw prompt logging. This update is not a full production load-test guarantee.
