"""AI providers for the assistant (BE-12, BE-16 specs/backend/16_assistant_agent.md).

Off unless the super admin turns it on in Settings (llm.enabled = true) and enters at least one API key
(stored encrypted, never returned or logged). Providers: Claude (Anthropic SDK), OpenAI (GPT), Groq and
Google Gemini (HTTPS with httpx). They are tried in llm.order; any error, timeout, refusal or unusable
reply moves on to the next one (failover).

BE-16: the assistant answers only from the database. A provider classifies a question that matched no keyword
into one of the assistant's topics; its classification text is never shown to the visitor.
BE-23: when the question fits no topic, a provider may write the answer from DCAB's facts (database rows) only,
or reply NO_ANSWER. Nothing about the person asking is sent: only the question text and DCAB's public facts."""
import json
import logging
import re

import anthropic
import httpx

from ..settings_admin import get_setting

log = logging.getLogger("dcab.llm")
DEFAULT_MODEL = "claude-opus-5-5"
PROVIDERS = ("claude", "openai", "groq", "gemini")
LABELS = {"claude": "Claude", "openai": "OpenAI (GPT)", "groq": "Groq", "gemini": "Google Gemini"}
DEFAULT_MODELS = {"claude": DEFAULT_MODEL, "openai": "gpt-5-mini", "groq": "llama-3.3-70b-versatile",
                  "gemini": "gemini-2.5-flash"}
KEY_SETTINGS = {"claude": "llm.api_key", "openai": "llm.openai_api_key", "groq": "llm.groq_api_key",
                "gemini": "llm.gemini_api_key"}
MODEL_SETTINGS = {"claude": "llm.model", "openai": "llm.openai_model", "groq": "llm.groq_model",
                  "gemini": "llm.gemini_model"}
# Models that accept server-side refusal fallbacks and the effort setting (claude-api reference).
FALLBACK_MODELS = {"claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5", "claude-fable-5-2", "claude-fable-5-1"}
EFFORT_MODELS = FALLBACK_MODELS | {"claude-haiku-5-5", "claude-sonnet-5", "claude-opus-4-8", "claude-opus-4-7"}
TIMEOUT_SECONDS = 20.0
OPENAI_URL = "https://api.openai.com/v1/chat/completions"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

SYSTEM = """You are the website assistant of the Data Center Association of Bangladesh (DCAB).
Answer the visitor's question in at most 120 words, in the language they wrote in (English or Bangla).
Use only the DCAB facts below. If the facts do not answer the question, say so briefly and suggest the
Contact page (https://dcaban.org/contact). Never invent fees, dates, names or rules. Plain text only.

DCAB facts:
{facts}"""

CLASSIFY = """You route questions for the website chat of the Data Center Association of Bangladesh (DCAB).
Do not answer the question. Choose the one topic it is about from this list, or "other" if none fits:
{topics}
If the topic is "directory" and the visitor names a person, organization, profession or city to look
for, put that search text in "query" (at most 60 characters), else use "".
The question may be in English or Bangla. Reply with JSON only, exactly:
{{"topic": "<topic id>", "query": "<text or empty>"}}"""


# --- configuration ---------------------------------------------------------------------------------------------------

def enabled(db) -> bool:
    return (get_setting(db, "llm.enabled") or "").lower() == "true"


def order(db) -> list[str]:
    raw = get_setting(db, "llm.order") or ",".join(PROVIDERS)
    names = [n.strip() for n in raw.split(",") if n.strip() in PROVIDERS]
    names = list(dict.fromkeys(names))
    return names + [p for p in PROVIDERS if p not in names]  # a provider left out is still tried last


def providers(db, require_enabled: bool = True) -> list[dict]:
    """[{"name", "model", "api_key"}] in failover order, only those with a key."""
    if require_enabled and not enabled(db):
        return []
    out = []
    for name in order(db):
        key = get_setting(db, KEY_SETTINGS[name])
        if key:
            out.append({"name": name, "model": get_setting(db, MODEL_SETTINGS[name]) or DEFAULT_MODELS[name],
                        "api_key": key})
    return out


def config(db) -> dict | None:
    """BE-12 shape: the Claude settings when the assistant may use Claude, else None."""
    for p in providers(db):
        if p["name"] == "claude":
            return {"model": p["model"], "api_key": p["api_key"]}
    return None


# --- one request per provider ----------------------------------------------------------------------------------------

def _claude(cfg: dict, system: str, user: str, max_tokens: int = 4000) -> str | None:
    model = cfg["model"]
    client = anthropic.Anthropic(api_key=cfg["api_key"], timeout=TIMEOUT_SECONDS, max_retries=1)
    params = {"model": model, "max_tokens": max_tokens, "system": system,
              "messages": [{"role": "user", "content": user}]}
    if model in EFFORT_MODELS:
        params["output_config"] = {"effort": "low"}  # short replies
    try:
        if model in FALLBACK_MODELS:
            resp = client.beta.messages.create(betas=["server-side-fallback-2026-07-01"], fallbacks="default",
                                               **params)
        else:
            resp = client.messages.create(**params)
    except anthropic.RateLimitError:
        log.warning("llm rate limited", extra={"provider": "claude"})
        return None
    except anthropic.APIStatusError as e:
        log.warning("llm error", extra={"provider": "claude", "status": e.status_code, "error": type(e).__name__})
        return None
    except anthropic.APIConnectionError as e:
        log.warning("llm unreachable", extra={"provider": "claude", "error": type(e).__name__})
        return None
    if resp.stop_reason == "refusal":
        log.info("llm refused", extra={"provider": "claude"})
        return None
    text = "".join(b.text for b in resp.content if getattr(b, "type", None) == "text").strip()
    return text[:2000] or None


def complete(cfg: dict, facts: str, question: str) -> str | None:
    """One Claude request with DCAB's facts as the system prompt (used by the settings test)."""
    return _claude(cfg, SYSTEM.format(facts=facts), question)


def _post(url: str, headers: dict, body: dict) -> dict:
    with httpx.Client(timeout=TIMEOUT_SECONDS) as http:
        r = http.post(url, headers=headers, json=body)
    r.raise_for_status()
    return r.json()


def _openai_style(url: str, cfg: dict, system: str, user: str, max_tokens: int) -> str | None:
    body = {"model": cfg["model"], "messages": [{"role": "system", "content": system},
                                                 {"role": "user", "content": user}]}
    # OpenAI's newer models take max_completion_tokens; Groq takes max_tokens
    body["max_completion_tokens" if url == OPENAI_URL else "max_tokens"] = max_tokens
    data = _post(url, {"Authorization": f"Bearer {cfg['api_key']}"}, body)
    choice = (data.get("choices") or [{}])[0]
    if choice.get("finish_reason") == "content_filter":
        return None
    return ((choice.get("message") or {}).get("content") or "").strip()[:2000] or None


def _gemini(cfg: dict, system: str, user: str, max_tokens: int) -> str | None:
    body = {"systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"maxOutputTokens": max_tokens}}
    data = _post(GEMINI_URL.format(model=cfg["model"]), {"x-goog-api-key": cfg["api_key"]}, body)
    parts = (((data.get("candidates") or [{}])[0].get("content") or {}).get("parts")) or []
    return "".join(p.get("text", "") for p in parts).strip()[:2000] or None


def call(p: dict, system: str, user: str, max_tokens: int = 2000) -> str | None:
    """Ask one provider. Returns its text, or None on any failure (logged without the key or question)."""
    if p["name"] == "claude":
        return _claude(p, system, user, max_tokens)
    try:
        if p["name"] == "gemini":
            return _gemini(p, system, user, max_tokens)
        return _openai_style(OPENAI_URL if p["name"] == "openai" else GROQ_URL, p, system, user, max_tokens)
    except httpx.HTTPStatusError as e:
        log.warning("llm error", extra={"provider": p["name"], "status": e.response.status_code})
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError, AttributeError) as e:
        log.warning("llm unreachable", extra={"provider": p["name"], "error": type(e).__name__})
    return None


def ask_provider(p: dict, facts: str, question: str) -> str | None:
    """A plain question with DCAB's facts (the settings test)."""
    if p["name"] == "claude":
        return complete({"model": p["model"], "api_key": p["api_key"]}, facts, question)
    return call(p, SYSTEM.format(facts=facts), question, 300)


# --- classification with failover ------------------------------------------------------------------------------------

JSON_OBJECT = re.compile(r"\{.*?\}", re.S)

NO_ANSWER = "NO_ANSWER"
ANSWER = """You are the website assistant of the Data Center Association of Bangladesh (DCAB).
Answer the visitor's question using ONLY the DCAB facts below. Rules:
- Never invent or guess fees, dates, names, numbers, rules or links that are not in the facts.
- At most 150 words, plain text (no Markdown, no tables), friendly and clear.
- {language}
- If the facts do not contain the answer, reply with exactly NO_ANSWER and nothing else.

DCAB facts:
{facts}"""
LANGUAGE = {"en": "Reply in English.", "bn": "Reply in Bangla (Bengali script).",
            None: "Reply in the language of the question (English or Bangla)."}


def usable_answer(reply: str | None) -> str | None:
    """BE-23: the provider's answer text, or None for NO_ANSWER, empty or JSON-looking replies."""
    t = (reply or "").strip()
    if (not t or NO_ANSWER in t.upper().replace(" ", "_") or t.startswith(("{", "["))
            or re.search(r'\{\s*"', t)):  # any JSON object: routing text, never an answer
        return None
    return t[:1500]


def answer_from_facts(db, question: str, facts: str, lang: str | None) -> dict | None:
    """BE-23: the first provider (failover order) that writes a usable answer from the facts.
    Returns {"answer", "provider"} or None (off, no key, NO_ANSWER, or every provider failed)."""
    system = ANSWER.format(language=LANGUAGE.get(lang, LANGUAGE[None]), facts=facts)
    for p in providers(db):
        reply = call(p, system, question, 600)
        if reply is not None and NO_ANSWER in reply.strip().upper().replace(" ", "_"):
            log.info("llm no answer", extra={"provider": p["name"]})
            return None  # the facts do not answer it: another provider has the same facts
        text_ = usable_answer(reply)
        if text_:
            log.info("llm answered", extra={"provider": p["name"]})
            return {"answer": text_, "provider": p["name"]}
        log.info("llm failover", extra={"provider": p["name"]})
    return None


def parse_route(reply: str | None, topics: dict[str, str]) -> dict | None:
    """{"topic", "query"} from a provider's reply, or None when it is not usable."""
    if not reply:
        return None
    m = JSON_OBJECT.search(reply)
    if not m:
        return None
    try:
        data = json.loads(m.group(0))
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    topic = str(data.get("topic") or "").strip().lower()
    if topic != "other" and topic not in topics:
        return None
    query = data.get("query") if isinstance(data.get("query"), str) else ""
    return {"topic": topic, "query": query.strip()[:60]}


def classify(db, question: str, topics: dict[str, str]) -> dict | None:
    """Route the question to a topic id (or "other") with the first provider that gives a usable reply.
    Returns {"topic", "query", "provider"} or None when no provider is on or every one failed."""
    system = CLASSIFY.format(topics="\n".join(f'- "{k}": {v}' for k, v in topics.items()))
    for p in providers(db):
        route = parse_route(call(p, system, question, 200), topics)
        if route is not None:
            log.info("llm routed", extra={"provider": p["name"], "assistant": route["topic"]})
            return {**route, "provider": p["name"]}
        log.info("llm failover", extra={"provider": p["name"]})
    return None
