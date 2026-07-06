# Scenario Simulator v2 — CE Practice & Grading Loop

A Claude-powered practice tool for Customer Engineers. A **persona agent** plays a
realistic cloud customer with a *hidden objective* the CE must uncover through good
discovery; a **coach agent** then grades the whole conversation against a competency
rubric and returns a scorecard with turn-level evidence. Every transcript and score
lands in **BigQuery** so skill growth is queryable over time.

Built for the GCP Claude Champions CE Capstone (Builder track). It extends my 2023
[Customer-Scenario-Simulator](https://github.com/isaacattuah/Customer-Scenario-Simulator)
(a Colab notebook on the now-deprecated PaLM `chat-bison`) into a deployable service.

### The role-play (CE view — hidden objective concealed)
![Role-play UI](docs/demo-1-roleplay.png)

### The scorecard (per-dimension scores, turn-level evidence, hidden-objective reveal)
![Scorecard](docs/demo-2-scorecard.png)

---

## Why this exists

CEs get very few low-stakes reps at the conversations that matter most — the angry
customer, the concealed cost concern, the "we're evaluating AWS" objection. v1 could
generate a scenario but had no real feedback loop: one unstructured "give feedback"
prompt, no rubric, no scores, nothing persisted. v2 turns it into a measurable
practice-and-grading loop.

| | v1 (2023) | v2 (this build) |
|---|---|---|
| Model | `chat-bison` / `text-bison` (deprecated PaLM) | **Claude Sonnet 4.5** via Vertex AI |
| Interface | Colab notebook | **FastAPI** app on **Cloud Run** + web UI |
| Persona | random adjective + area | structured persona agent w/ **hidden objectives** & state |
| Feedback | one freeform prompt | **rubric-based LLM-as-judge**, per-dimension scores + evidence |
| Storage | TXT/PDF to GCS | transcripts + scores to **BigQuery** (leaderboard view) |

## Capstone requirements → how this meets them

**≥2 Claude / agentic patterns (this uses three):**
- **Agents** — two cooperating agents with distinct system prompts and state: a
  persona agent (plays the customer) and a coach agent (grades the transcript).
- **Evals** — a rubric-anchored LLM-as-judge, *plus* a "grade the grader" harness
  ([`evals/judge_consistency.py`](evals/judge_consistency.py)) that runs golden
  transcripts through the judge repeatedly to test consistency, calibration, and ranking.
- **Context engineering** — the persona *card* (structured JSON) and conversation
  state are injected as modular context; the rubric YAML is injected into the judge
  prompt. Hidden objectives are withheld from the CE and revealed only to the coach.

**≥1 GCP service beyond the inference layer:**
- **BigQuery** — `sessions`, `turns`, `scores` tables + a `leaderboard` view.
- **Cloud Run** — hosts the FastAPI app (source-based deploy, scales to zero).

## Architecture

```
CE (browser / curl)
  → Cloud Run (FastAPI)
      → Persona Agent  (Claude Sonnet 4.5 on Vertex AI)   # plays the customer
      → Coach Agent    (Claude Sonnet 4.5 on Vertex AI)   # grades vs rubric → JSON
  → BigQuery: sessions, turns, scores  (+ leaderboard view)
```

## Layout

```
simulator-v2/
  app/
    main.py            # FastAPI routes: /health /session/new /chat /grade + UI
    persona.py         # persona generation + in-character reply
    coach.py           # LLM-as-judge: loads rubric, returns structured scores JSON
    bq.py              # BigQuery persistence (fail-soft)
    config.py          # env + Vertex client factory (ADC auth, no keys)
    rubric.yaml        # CE competency rubric (source of truth)
    prompts/
      persona_system.md
      coach_system.md
    templates/index.html
  evals/
    judge_consistency.py     # grade-the-grader harness
    golden_transcripts/      # strong / mixed / weak, hand-labeled
    expected.yaml            # expected score ranges + ranking
  infra/
    schema.sql         # BigQuery DDL: sessions, turns, scores, leaderboard view
    deploy.sh          # provision BQ + gcloud run deploy
  Dockerfile
  requirements.txt
```

## Run locally

```bash
cp .env.example .env            # adjust PROJECT_ID / REGION if needed
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
gcloud auth application-default login   # ADC for Vertex + BigQuery

# BQ_ENABLED=false runs the full loop without BigQuery
BQ_ENABLED=false uvicorn app.main:app --reload --port 8080
# open http://localhost:8080
```

API smoke test:
```bash
curl localhost:8080/health
SID=$(curl -s localhost:8080/session/new -H 'content-type: application/json' \
      -d '{"ce_name":"me","personality":"frugal","product_area":"Compute"}' | jq -r .session_id)
curl -s localhost:8080/chat  -H 'content-type: application/json' \
      -d "{\"session_id\":\"$SID\",\"message\":\"What's driving the frustration, and what would success look like?\"}"
curl -s localhost:8080/grade -H 'content-type: application/json' -d "{\"session_id\":\"$SID\"}"
```

## Deploy (Cloud Run + BigQuery)

```bash
./infra/deploy.sh      # enables APIs, creates BQ dataset/tables/view, deploys the service
```

## Validate the judge

```bash
python -m evals.judge_consistency --runs 3
```
See [`evals/README`](evals/) for what consistency / calibration / ranking mean and the
finding that one run surfaced (a miscalibrated *label*, not a judge error).

## Design choices

- **Auth**: Application Default Credentials only — no API keys in code.
- **JSON safety**: the coach must return schema-valid JSON; on a parse failure it gets
  one repair retry before erroring.
- **Fail-soft persistence**: if BigQuery is unreachable, the app keeps working; writes
  are best-effort so a live demo never hard-crashes on a creds hiccup.
- **In-memory session state**: intentional for a scale-to-zero single-instance demo;
  durable data lives in BigQuery.
- **`/health`, not `/healthz`**: Google Front End intercepts the literal path
  `/healthz` on Cloud Run and returns its own 404 before the request reaches the
  container, so the health endpoint is exposed at `/health` (both are registered).
