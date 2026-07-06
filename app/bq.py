"""BigQuery persistence: sessions, turns, scores.

Every graded session lands here so CE skill growth is queryable over time (the
"leaderboard" view aggregates average score by dimension). Writes use streaming
inserts and fail soft: if BigQuery is unreachable or disabled, the app keeps
working — persistence is best-effort so a demo never hard-crashes on a creds issue.
"""
from __future__ import annotations

import datetime
import json
from typing import Any

from .config import BQ_DATASET, BQ_ENABLED, PROJECT_ID

_client = None


def _get_client():
    global _client
    if _client is None:
        from google.cloud import bigquery

        _client = bigquery.Client(project=PROJECT_ID)
    return _client


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def save_session(session_id: str, card: dict[str, Any], ce_name: str) -> None:
    if not BQ_ENABLED:
        return
    try:
        table = f"{PROJECT_ID}.{BQ_DATASET}.sessions"
        row = {
            "session_id": session_id,
            "created_at": _now(),
            "ce_name": ce_name,
            "product_area": card.get("product_area"),
            "persona_json": json.dumps(card),
        }
        _insert(table, [row])
    except Exception as e:  # fail soft
        print(f"[bq] save_session skipped: {e}")


def save_turns(session_id: str, turns: list[dict[str, str]]) -> None:
    if not BQ_ENABLED:
        return
    try:
        table = f"{PROJECT_ID}.{BQ_DATASET}.turns"
        rows = [
            {
                "session_id": session_id,
                "turn_no": i,
                "role": t["role"],
                "content": t["content"],
                "ts": _now(),
            }
            for i, t in enumerate(turns, start=1)
        ]
        _insert(table, rows)
    except Exception as e:
        print(f"[bq] save_turns skipped: {e}")


def save_scores(
    session_id: str, ce_name: str, scorecard: dict[str, Any]
) -> None:
    if not BQ_ENABLED:
        return
    try:
        table = f"{PROJECT_ID}.{BQ_DATASET}.scores"
        graded_at = _now()
        rows = [
            {
                "session_id": session_id,
                "ce_name": ce_name,
                "dimension": s["dimension"],
                "score": int(s["score"]),
                "evidence": s.get("evidence", ""),
                "hidden_objective_uncovered": bool(
                    scorecard.get("hidden_objective_uncovered", False)
                ),
                "graded_at": graded_at,
            }
            for s in scorecard["scores"]
        ]
        _insert(table, rows)
    except Exception as e:
        print(f"[bq] save_scores skipped: {e}")


def _insert(table: str, rows: list[dict[str, Any]]) -> None:
    errors = _get_client().insert_rows_json(table, rows)
    if errors:
        print(f"[bq] insert errors on {table}: {errors}")
