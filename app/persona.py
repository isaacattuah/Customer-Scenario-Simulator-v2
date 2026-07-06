"""Persona agent: generates a customer persona card and plays the customer.

Context-engineering pattern: the persona *card* is a structured JSON object that is
injected into the persona system prompt. Conversation state (turns) is maintained
separately and passed as the message history. The card, not a giant prompt, is what
makes each customer distinct — and its `hidden_objectives` are withheld from the CE
but handed to the coach at grading time.
"""
from __future__ import annotations

import json
import pathlib
import random
from typing import Any

from .config import MODEL_ID, get_client

_PROMPT_DIR = pathlib.Path(__file__).parent / "prompts"
_PERSONA_SYSTEM = (_PROMPT_DIR / "persona_system.md").read_text()

# Ported from the v1 Colab notebook (Customer-Scenario-Simulator).
PERSONALITIES = [
    "impatient",
    "dissatisfied",
    "angry",
    "frugal",
    "clueless",
    "defective object",
    "feature request",
]
PRODUCT_AREAS = [
    "Compute",
    "Storage",
    "Database",
    "Networking",
    "Big Data",
    "Machine Learning",
]

# Schema the generator must return. Kept small and explicit so generation is cheap
# and parsing is reliable (token efficiency: we ask for exactly these fields).
_CARD_SCHEMA = """{
  "customer_name": "string - a realistic full name",
  "role": "string - their job title",
  "company": "string - company name",
  "company_context": "string - 1-2 sentences: industry, size, what they run on cloud",
  "personality": "string - echo the personality you were given",
  "product_area": "string - echo the GCP product area you were given",
  "emotional_state": "string - their current mood in one phrase",
  "surface_complaint": "string - the problem they will open with, 1-2 sentences",
  "hidden_objectives": ["string - 1 to 2 real underlying concerns they will NOT volunteer"]
}"""


def generate_persona_card(
    personality: str | None = None, product_area: str | None = None
) -> dict[str, Any]:
    """Use Claude to generate a rich, self-consistent persona card as JSON."""
    personality = personality or random.choice(PERSONALITIES)
    product_area = product_area or random.choice(PRODUCT_AREAS)

    prompt = f"""Generate a realistic cloud customer persona for a Customer Engineer
role-play exercise.

Personality: {personality}
GCP product area: {product_area}

The customer has a SURFACE complaint they lead with, and 1-2 HIDDEN objectives —
real concerns (often about cost, risk, an internal stakeholder, a looming deadline,
or a competitor) they will NOT say out loud unless the CE uncovers them through good
discovery questions. Make the hidden objective genuinely distinct from the surface
complaint, so uncovering it requires real probing.

Return ONLY valid JSON matching this schema, no markdown fences:
{_CARD_SCHEMA}"""

    client = get_client()
    msg = client.messages.create(
        model=MODEL_ID,
        max_tokens=800,
        messages=[{"role": "user", "content": prompt}],
    )
    card = _extract_json(msg.content[0].text)
    # Guarantee the requested traits survive even if the model paraphrased them.
    card["personality"] = personality
    card["product_area"] = product_area
    card.setdefault("hidden_objectives", [])
    return card


def public_view(card: dict[str, Any]) -> dict[str, Any]:
    """The CE-facing view of a persona card: hidden objectives stripped out."""
    return {k: v for k, v in card.items() if k != "hidden_objectives"}


def persona_reply(card: dict[str, Any], history: list[dict[str, str]]) -> str:
    """Generate the customer's next in-character reply given conversation history.

    `history` is the running list of {role, content} where role is 'user' (the CE)
    or 'assistant' (the customer). The persona card is injected as system context.
    """
    system = _PERSONA_SYSTEM.replace("{persona_card}", json.dumps(card, indent=2))
    client = get_client()
    msg = client.messages.create(
        model=MODEL_ID,
        max_tokens=600,
        system=system,
        messages=history,
    )
    return msg.content[0].text


def _extract_json(text: str) -> dict[str, Any]:
    """Parse JSON from a model response, tolerating stray markdown fences."""
    text = text.strip()
    if text.startswith("```"):
        text = text.split("```", 2)[1]
        if text.startswith("json"):
            text = text[4:]
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end != -1:
        text = text[start : end + 1]
    return json.loads(text)
