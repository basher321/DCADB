"""Optional Claude answers for the assistant chat (BE-12, specs/backend/12_super_admin_settings.md).

Off unless the super admin turns it on in Settings (llm.enabled = true) and enters an Anthropic API key
(llm.api_key, stored encrypted, never returned or logged). The keyword answers stay first: only a
question that matches no keyword reaches Claude, with DCAB's own facts (fees and events read live, the
staff-written answers) as the only material it may answer from. Any error, timeout or refusal falls
back to the fixed answer. Nothing about the person asking is sent: only the question text."""
import logging

import anthropic

from ..settings_admin import get_setting

log = logging.getLogger("dcab.llm")
DEFAULT_MODEL = "claude-opus-5-5"
# Models that accept server-side refusal fallbacks and the effort setting (claude-api reference).
FALLBACK_MODELS = {"claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5", "claude-fable-5-2", "claude-fable-5-1"}
EFFORT_MODELS = FALLBACK_MODELS | {"claude-haiku-5-5", "claude-sonnet-5", "claude-opus-4-8", "claude-opus-4-7"}
TIMEOUT_SECONDS = 20.0

SYSTEM = """You are the website assistant of the Data Center Association of Bangladesh (DCAB).
Answer the visitor's question in at most 120 words, in the language they wrote in (English or Bangla).
Use only the DCAB facts below. If the facts do not answer the question, say so briefly and suggest the
Contact page (https://dcaban.org/contact). Never invent fees, dates, names or rules. Plain text only.

DCAB facts:
{facts}"""


def config(db) -> dict | None:
    """{"model", "api_key"} when the assistant may use Claude, else None."""
    if (get_setting(db, "llm.enabled") or "").lower() != "true":
        return None
    key = get_setting(db, "llm.api_key")
    if not key:
        return None
    return {"model": get_setting(db, "llm.model") or DEFAULT_MODEL, "api_key": key}


def complete(cfg: dict, facts: str, question: str) -> str | None:
    """One Claude request. Returns the answer text, or None on any failure or refusal."""
    model = cfg["model"]
    client = anthropic.Anthropic(api_key=cfg["api_key"], timeout=TIMEOUT_SECONDS, max_retries=1)
    params = {"model": model, "max_tokens": 4000, "system": SYSTEM.format(facts=facts),
              "messages": [{"role": "user", "content": question}]}
    if model in EFFORT_MODELS:
        params["output_config"] = {"effort": "low"}  # short chat answers
    try:
        if model in FALLBACK_MODELS:
            resp = client.beta.messages.create(betas=["server-side-fallback-2026-07-01"], fallbacks="default",
                                               **params)
        else:
            resp = client.messages.create(**params)
    except anthropic.RateLimitError:
        log.warning("llm rate limited")
        return None
    except anthropic.APIStatusError as e:
        log.warning("llm error", extra={"status": e.status_code, "error": type(e).__name__})
        return None
    except anthropic.APIConnectionError as e:
        log.warning("llm unreachable", extra={"error": type(e).__name__})
        return None
    if resp.stop_reason == "refusal":
        log.info("llm refused")
        return None
    text = "".join(b.text for b in resp.content if getattr(b, "type", None) == "text").strip()
    return text[:2000] or None
