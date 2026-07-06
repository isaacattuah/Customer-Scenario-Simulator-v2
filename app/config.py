"""Central config + Claude (Vertex AI) client factory.

All model access goes through Vertex AI Model Garden using Application Default
Credentials — no API keys in code. Settings come from env vars so the same image
runs locally and on Cloud Run.
"""
from __future__ import annotations

import functools
import os

from anthropic import AnthropicVertex

# --- Environment (override via .env / Cloud Run env vars) ---------------------
PROJECT_ID = os.environ.get("PROJECT_ID", "css-genai-capstone")
REGION = os.environ.get("REGION", "us-east5")
# Claude Sonnet 4.5 on Vertex AI Model Garden (verified available in us-east5).
MODEL_ID = os.environ.get("MODEL_ID", "claude-sonnet-4-5@20250929")

# BigQuery destination for transcripts + scores.
BQ_DATASET = os.environ.get("BQ_DATASET", "scenario_simulator")
# When false, the app runs fully without BigQuery (local dev / no-creds demo).
BQ_ENABLED = os.environ.get("BQ_ENABLED", "true").lower() == "true"


@functools.lru_cache(maxsize=1)
def get_client() -> AnthropicVertex:
    """Return a cached AnthropicVertex client (ADC auth)."""
    return AnthropicVertex(project_id=PROJECT_ID, region=REGION)
