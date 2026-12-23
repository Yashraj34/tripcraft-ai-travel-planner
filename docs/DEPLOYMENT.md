# Deployment, GitHub and credible interview proof

## Before public sharing
- Verify course redistribution terms and attribution; this is a course adaptation with AI assistance, not unaided work.
- Use only demo/sample data, not internal EXL files or customer data.
- Create a fresh private repository initially; make it public only after checking source rights and secrets.
- First run both `python -m pytest -q` and `python eval.py`.
- Run `python eval.py --live --out live_eval_results.json` privately with your Groq key. Verify each result and trace before claiming model performance.
- If desired, run optional semantic eval after downloading the model. A lexical fallback does not count as a semantic pass.

## GitHub (Windows PowerShell)
Open the extracted root folder. Create an empty repository named `tripcraft-ai-travel-planner` on GitHub (no auto-generated README). Then:

```powershell
git init
git branch -M main
git add .
git status
git diff --cached --stat
git commit -m "Initial TripCraft V2 portfolio project"
git remote add origin https://github.com/YOUR_USERNAME/tripcraft-ai-travel-planner.git
git push -u origin main
```

Replace YOUR_USERNAME with your actual account name. Before committing, confirm `.env`, `.streamlit/secrets.toml`, local model weights, credentials and private logs are absent from the staged list. The project has a .gitignore, but you must inspect the staged files. Authenticate Git using the official GitHub workflow; never put a token into the URL.

Open Actions in the repo. The provided workflow installs dev dependencies, runs pytest, produces JUnit and coverage reports, runs offline eval, and uploads evidence files. Fix failures instead of claiming CI passed. Only add a README CI badge after a real workflow run. Link the workflow and artifacts in your README.

## Streamlit Community Cloud
1. Visit https://share.streamlit.io/ and connect your GitHub account.
2. Create an app, select the repository and branch `main`, and entrypoint `app.py`.
3. Select Python 3.12 when available. `requirements.txt` installs the deployment dependencies without large Torch wheels.
4. Deploy the no-key version first. In Advanced settings / Secrets, use
```toml
ENABLE_AI = "false"
RAG_BACKEND = "chroma-tfidf"
```
5. Open the resulting actual URL, test Goa form, itinerary, Evidence tab, JSON export. Copy your real URL into GitHub README; do not invent one.
6. When Groq live eval succeeds, for a private or controlled demo you can configure root-level secrets:
```toml
ENABLE_AI = "true"
GROQ_API_KEY = "YOUR_PRIVATE_KEY"
GROQ_MODEL = "openai/gpt-oss-20b"
RAG_BACKEND = "chroma-tfidf"
AI_SESSION_LIMIT = "5"
AI_REQUESTS_PER_HOUR = "20"
```
Never write an actual key in README. Set provider-side quota/spend controls if available. The process-local limits are not secure distributed abuse prevention. Public no-key mode is recommended; for the interview, use a privately controlled AI deployment or run locally. If credentials are exposed, rotate them immediately. Community Cloud hosting is not guaranteed uptime. No Torch on cloud by default: explain TF-IDF retrieval vs semantic mode on your local machine.

Official instructions:
- https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy
- https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management
- https://docs.github.com/en/actions/tutorials/build-and-test-code/python

## Docker (optional, Docker Desktop required)

```powershell
docker build -t tripcraft:v2 .
docker run --rm -p 8501:8501 tripcraft:v2
```

Open localhost:8501. For local AI mode only, pass `--env-file .env` **before** the image name; do not copy .env into the image. The default build has no MiniLM weights. This Dockerfile was not built in the assistant environment; test on your laptop. Docker is a way to package the service, not a CI or deployment platform by itself.

## Interview showcase checklist
- Repository link: actual public URL after rights review.
- Hosted demo link: actual working URL, not a screenshot or mockup.
- CI: real green workflow and verified evidence artifacts.
- Report: offline metrics, live results if tested, limitations, latency environment and date.
- Screen recording 90–120 seconds: (1) enter Goa/4/3/12000, (2) show cost and four-day itinerary, (3) inspect Evidence and retrieval, (4) ask a follow-up in live AI mode, (5) open CI run. Don't reveal .env or API keys.
- Screen-share backup: run local no-key app if the host sleeps, and show live results file from a verified run.
- Independent commit: add weather tool, tests, eval case, and a README update. Explain the diff and why you chose the design.

Describe your own contributions truthfully. A publicly deployed sample project is not proof of production experience at scale; the evidence above demonstrates implementation, debugging, integration and testing.
