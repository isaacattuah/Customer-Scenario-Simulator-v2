# Scenario Simulator v2: A Practice & Grading Loop for CEs
*GCP Claude Champions — CE Capstone (Builder track) · Isaac Attuah*

**The problem.** CEs get very few low-stakes reps at the conversations that matter
most — the angry customer, the concealed cost concern, the "we're already looking at
AWS" objection. In 2023 I built the [Customer Scenario Simulator](https://github.com/isaacattuah/Customer-Scenario-Simulator),
a Colab notebook on `chat-bison` that could generate a practice scenario — but it had
no real feedback loop: one freeform "give feedback" prompt, no rubric, no scores,
nothing persisted. And its PaLM models are now deprecated.

**The solution.** v2 rebuilds it as a Claude-powered practice-and-grading loop on
Google Cloud:
- A **persona agent** (Claude Sonnet 4.5 on Vertex AI) plays a customer with a
  personality, a surface complaint, and *hidden objectives* the CE can only uncover
  through good discovery — e.g. an eng manager whose real problem isn't the Cloud SQL
  bill but a board pushing him toward an AWS proposal.
- A **coach agent** grades the full transcript against a 5-dimension CE rubric
  (discovery, technical accuracy, empathy, objection handling, next steps), returning
  per-dimension scores 1–5 with **turn-level evidence** — LLM-as-judge.
- **Cloud Run** hosts the FastAPI app; every transcript and score lands in
  **BigQuery**, with a `leaderboard` view so skill growth is queryable over time.

**Claude / agentic patterns (three).** *(1) Agents* — two cooperating agents with
distinct system prompts and state. *(2) Evals* — the rubric-anchored judge, plus a
"grade the grader" harness that runs hand-labeled golden transcripts through the judge
repeatedly. *(3) Context engineering* — persona cards, conversation state, and the
rubric are injected as structured, modular context; hidden objectives are withheld
from the CE and handed only to the coach at grading time.

**GCP services (beyond inference).** Cloud Run (hosting, scales to zero) + BigQuery
(`sessions`, `turns`, `scores` tables + leaderboard view).

**Demo.** New session → the CE sees the persona but *not* its hidden objective →
role-play 6–8 turns → instant scorecard that cites the exact turn where the CE
uncovered (or missed) the concealed concern → BigQuery `SELECT` of average score by
dimension.

**What I learned.** I validated the judge instead of trusting it. Across 3 runs each of
strong/mixed/weak transcripts, score spread was **0 on every dimension** and the judge
ranked them correctly (totals 25 / 13 / 7 out of 25). More useful: the eval initially
*failed* one cell — I'd labeled the weak CE's technical accuracy as 1–2, but the judge
kept scoring it 3 and was right (generic-but-not-wrong advice is rubric anchor 3, not
1). Grading the grader caught a bad label in **my** expectations, not the judge. Two
design rules did the heavy lifting: **anchored rubrics** (1/3/5 behavioral text the
judge can't inflate past) and **evidence-gated scoring** (no cited turn number → score
capped at 3), which killed hallucinated praise.

**Try it.** repo: `github.com/isaacattuah/Customer-Scenario-Simulator-v2`
