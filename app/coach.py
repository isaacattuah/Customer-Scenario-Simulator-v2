"""Coach agent (LLM-as-judge): grades a transcript against rubric.yaml.

The rubric is the source of truth. The coach receives the rubric, the FULL persona
card (including hidden objectives the CE never saw), and the numbered transcript,
then returns a structured scorecard as JSON. On a JSON parse failure we retry once
with a strict repair instruction — this is the one place model output must conform
to a schema, so we defend it explicitly.
"""
from __future__ import annotations

import json
import pathlib
from typing import Any

import yaml

from .config import MODEL_ID, get_client

_PROMPT_DIR = pathlib.Path(__file__).parent / "prompts"
_COACH_SYSTEM = (_PROMPT_DIR / "coach_system.md").read_text()
_RUBRIC_PATH = pathlib.Path(__file__).parent / "rubric.yaml"
_RUBRIC_YAML = _RUBRIC_PATH.read_text()
RUBRIC = yaml.safe_load(_RUBRIC_YAML)

DIMENSION_IDS = [d["id"] for d in RUBRIC["dimensions"]]


def format_transcript(turns: list[dict[str, str]]) -> str:
    """Render turns as a numbered transcript for the judge to cite by number."""
    lines = []
    for i, t in enumerate(turns, start=1):
        speaker = "CE" if t["role"] == "user" else "Customer"
        lines.append(f"[turn {i}] {speaker}: {t['content']}")
    return "\n".join(lines)


def grade(card: dict[str, Any], turns: list[dict[str, str]]) -> dict[str, Any]:
    """Grade a full conversation; returns a scorecard dict matching the rubric schema."""
    transcript = format_transcript(turns)
    system = (
        _COACH_SYSTEM.replace("{rubric_yaml}", _RUBRIC_YAML)
        .replace("{persona_card}", json.dumps(card, indent=2))
        .replace("{transcript}", transcript)
    )
    client = get_client()

    raw = _call(client, system)
    try:
        result = _parse_scorecard(raw)
    except (json.JSONDecodeError, ValueError):
        # One repair attempt: hand the bad output back and demand clean JSON.
        raw = _call(client, system, repair_of=raw)
        result = _parse_scorecard(raw)
    return result


def _call(client, system: str, repair_of: str | None = None) -> str:
    messages = [{"role": "user", "content": "Grade the conversation now."}]
    if repair_of is not None:
        messages = [
            {"role": "user", "content": "Grade the conversation now."},
            {"role": "assistant", "content": repair_of},
            {
                "role": "user",
                "content": (
                    "That was not valid JSON matching the output_schema. "
                    "Return ONLY the corrected JSON object — no prose, no markdown fences."
                ),
            },
        ]
    msg = client.messages.create(
        model=MODEL_ID, max_tokens=1500, system=system, messages=messages
    )
    return msg.content[0].text


def _parse_scorecard(text: str) -> dict[str, Any]:
    """Parse and lightly validate the scorecard JSON."""
    text = text.strip()
    if text.startswith("```"):
        text = text.split("```", 2)[1]
        if text.startswith("json"):
            text = text[4:]
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end != -1:
        text = text[start : end + 1]
    data = json.loads(text)

    if "scores" not in data or not isinstance(data["scores"], list):
        raise ValueError("missing scores list")
    for s in data["scores"]:
        if "dimension" not in s or "score" not in s:
            raise ValueError("score entry missing fields")
        s["score"] = int(s["score"])
    data.setdefault("hidden_objective_uncovered", False)
    return data
