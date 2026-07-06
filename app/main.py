"""FastAPI app: the practice-and-grading loop.

Routes:
  GET  /healthz       liveness + config echo
  POST /session/new   generate a persona; returns the CE-facing (redacted) card
  POST /chat          persona agent replies in character; state kept server-side
  POST /grade         coach agent scores the transcript; persists to BigQuery
  GET  /              minimal browser UI

Session state is an in-memory dict keyed by session_id. This is intentional for a
single-instance demo (min instances 0/1); durable data lives in BigQuery.
"""
from __future__ import annotations

import pathlib
import uuid
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from . import bq, coach, persona
from .config import MODEL_ID, PROJECT_ID, REGION

app = FastAPI(title="Scenario Simulator v2")

# session_id -> {"card": full persona card, "turns": [...], "ce_name": str, "graded": bool}
SESSIONS: dict[str, dict[str, Any]] = {}

_TEMPLATE = (pathlib.Path(__file__).parent / "templates" / "index.html").read_text()


class NewSessionReq(BaseModel):
    ce_name: str = "anonymous"
    personality: str | None = None
    product_area: str | None = None


class ChatReq(BaseModel):
    session_id: str
    message: str


class GradeReq(BaseModel):
    session_id: str


# Served at both paths: Google Front End intercepts the literal "/healthz" on
# Cloud Run (returns its own 404 before the request reaches the container), so
# "/health" is the canonical endpoint; "/healthz" stays for local convention.
@app.get("/health")
@app.get("/healthz")
def health() -> dict[str, Any]:
    return {"status": "ok", "project": PROJECT_ID, "region": REGION, "model": MODEL_ID}


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return _TEMPLATE


@app.post("/session/new")
def new_session(req: NewSessionReq) -> dict[str, Any]:
    card = persona.generate_persona_card(req.personality, req.product_area)
    session_id = uuid.uuid4().hex[:12]
    SESSIONS[session_id] = {
        "card": card,
        "turns": [],
        "ce_name": req.ce_name,
        "graded": False,
    }
    bq.save_session(session_id, card, req.ce_name)
    # Return the redacted card — the CE must NOT see hidden objectives.
    return {"session_id": session_id, "persona": persona.public_view(card)}


@app.post("/chat")
def chat(req: ChatReq) -> dict[str, Any]:
    sess = SESSIONS.get(req.session_id)
    if sess is None:
        raise HTTPException(404, "unknown session_id")
    sess["turns"].append({"role": "user", "content": req.message})
    reply = persona.persona_reply(sess["card"], sess["turns"])
    sess["turns"].append({"role": "assistant", "content": reply})
    return {"reply": reply, "turn_count": len(sess["turns"])}


@app.post("/grade")
def grade(req: GradeReq) -> dict[str, Any]:
    sess = SESSIONS.get(req.session_id)
    if sess is None:
        raise HTTPException(404, "unknown session_id")
    if not sess["turns"]:
        raise HTTPException(400, "no conversation to grade yet")

    scorecard = coach.grade(sess["card"], sess["turns"])

    # Persist transcript + scores once per session.
    if not sess["graded"]:
        bq.save_turns(req.session_id, sess["turns"])
        sess["graded"] = True
    bq.save_scores(req.session_id, sess["ce_name"], scorecard)

    # Reveal the hidden objectives now that grading is done (teaching moment).
    scorecard["revealed_hidden_objectives"] = sess["card"].get("hidden_objectives", [])
    return scorecard
