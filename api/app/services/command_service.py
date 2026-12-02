"""BE-19 super admin commands in the assistant chat (specs/backend/19_agent_site_and_commands.md).

The AI providers (failover as BE-16) plan; this API carries out. Every operation is one of this API's own
/v1/admin routes, run through the API itself with the super admin's own session, so the existing rules,
validation, permissions and audit rows apply unchanged. Look-ups (GET) run at once; a change (POST, PUT,
PATCH) only after the super admin confirms it in the chat. The command text and results are never logged.
"""
import json
import logging
import re
import time
from typing import Any

from cryptography.fernet import InvalidToken

from ..core import cache
from ..core.errors import AppError
from ..core.security import _link_fernet
from . import llm_service

log = logging.getLogger("dcab.assistant")

MAX_LOOKUPS = 6          # GET steps per message (and per confirm)
MAX_STEPS_KEPT = 10      # steps carried in a confirm token
RESULT_CHARS = 3500      # one result as the model sees it
SHOW_CHARS = 6000        # one result as the super admin sees it
TOKEN_TTL = 900          # seconds a confirm card stays valid
WRITE = ("POST", "PUT", "PATCH")
SKIP_PATH = re.compile(r"\.(csv|pdf|png)$")
SEGMENT = re.compile(r"^[A-Za-z0-9._@-]{1,100}$")

PLAN = """You are the operations agent of the DCAB website (Data Center Association of Bangladesh). You act for
a signed-in super admin through this website's own API. These are the only operations you can use:
{ops}

Reply with one JSON object only, no other text, exactly one of:
{{"action": "call", "method": "GET|POST|PUT|PATCH", "path": "/v1/admin/...", "query": {{}}, "body": {{}},
  "say": "<one short sentence: what this step does>"}}
{{"action": "done", "say": "<the answer or result for the super admin, plain text, at most 120 words>"}}
{{"action": "not_command"}}

Rules:
- not_command: the message is an ordinary question about DCAB (fees, events, leadership, how to apply ...)
  and asks for no admin data or admin action. The public assistant answers those.
- Look things up with GET before you change anything. Use only ids and values from earlier results or from
  the message; never invent ids. Fill path parameters like {{application_id}} with real values.
- Make at most one change (POST, PUT or PATCH) per reply. The super admin confirms every change before it
  runs; after a change runs you continue with the next step.
- Bodies and queries use exactly the listed field names. Leave out optional fields you do not need.
- If the request cannot be done with these operations, or a step failed and cannot be fixed, reply done and
  say so briefly in one short sentence. Reply in the language of the message (English or Bangla).
- Answer only from the results of the operations above (this website's database). Never answer from your own
  knowledge or any other source. A question that needs no admin data or action is not_command."""


# --- the operations: this API's own /v1/admin routes -------------------------------------------------------------

def _schema_type(schema: dict, components: dict) -> str:
    if "$ref" in schema:
        return schema["$ref"].rsplit("/", 1)[-1]
    if "enum" in schema:
        return "|".join(json.dumps(v) for v in schema["enum"])[:120]
    if "anyOf" in schema:
        return "|".join(_schema_type(x, components) for x in schema["anyOf"])[:120]
    if schema.get("type") == "array":
        return f"list[{_schema_type(schema.get('items') or {}, components)}]"
    return str(schema.get("type") or "any")


def _body_fields(ref: str, components: dict) -> str:
    model = components.get(ref.rsplit("/", 1)[-1]) or {}
    req = set(model.get("required") or [])
    return ", ".join(f"{n}{'' if n in req else '?'}: {_schema_type(p, components)}"
                     for n, p in (model.get("properties") or {}).items())


def _path_regex(path: str) -> re.Pattern:
    parts = ["[^/]+" if p.startswith("{") and p.endswith("}") else re.escape(p) for p in path.split("/")]
    return re.compile("^" + "/".join(parts) + "$")


def operations() -> list[dict]:
    """[{"method", "path", "regex", "line"}] for every /v1/admin route of this API (from its own OpenAPI
    description), except file uploads (multipart bodies) and file downloads (.csv, .pdf, .png)."""
    def build():
        from ..main import app
        spec = app.openapi()
        components = (spec.get("components") or {}).get("schemas") or {}
        ops = []
        for path, item in sorted(spec.get("paths", {}).items()):
            if not path.startswith("/v1/admin") or SKIP_PATH.search(path):
                continue
            for method, op in item.items():
                m = method.upper()
                if m not in ("GET",) + WRITE:
                    continue
                content = ((op.get("requestBody") or {}).get("content") or {})
                if any(k.startswith("multipart/") or k == "application/x-www-form-urlencoded" for k in content):
                    continue
                query = ", ".join(p["name"] + ("" if p.get("required") else "?")
                                  for p in op.get("parameters") or [] if p.get("in") == "query")
                ref = ((content.get("application/json") or {}).get("schema") or {}).get("$ref")
                doc = (op.get("description") or op.get("summary") or "").strip().splitlines()
                line = f"{m} {path}" + (f" query({query})" if query else "") +                     (f" body{{{_body_fields(ref, components)}}}" if ref else "") +                     (f" -- {doc[0][:140]}" if doc else "")
                ops.append({"method": m, "path": path, "line": line, "regex": _path_regex(path)})
        return ops
    return cache.get_or_set(("command-ops",), 3600, build)


def allowed(method: str, path: str) -> bool:
    segments = path.split("/")[1:]
    if not path.startswith("/v1/admin/") or any(not SEGMENT.fullmatch(s) or set(s) == {"."} for s in segments):
        return False
    return any(o["method"] == method and o["regex"].match(path) for o in operations())


# --- planning with failover ----------------------------------------------------------------------------------------

def _first_json(reply: str | None) -> dict | None:
    if not reply:
        return None
    i = reply.find("{")
    while i != -1:
        try:
            data, _ = json.JSONDecoder().raw_decode(reply[i:])
            return data if isinstance(data, dict) else None
        except ValueError:
            i = reply.find("{", i + 1)
    return None


def parse_step(reply: str | None) -> dict | None:
    data = _first_json(reply)
    if not data:
        return None
    action = data.get("action")
    if action == "not_command":
        return {"action": "not_command"}
    if action == "done":
        say = data.get("say")
        return {"action": "done", "say": say.strip()[:1200]} if isinstance(say, str) and say.strip() else None
    if action != "call":
        return None
    method = str(data.get("method") or "").upper()
    path = str(data.get("path") or "").split("?")[0]
    query = data.get("query") or {}
    body = data.get("body")
    if method not in ("GET",) + WRITE or not isinstance(query, dict) or (body is not None and not isinstance(body, dict)):
        return None
    say = data.get("say") if isinstance(data.get("say"), str) else ""
    return {"action": "call", "method": method, "path": path, "query": query,
            "body": body if method in WRITE else None, "say": say.strip()[:300]}


def _transcript(command: str, steps: list[dict]) -> str:
    out = [f"The super admin's message:\n{command}"]
    if steps:
        out.append("Steps so far:")
        for i, s in enumerate(steps, 1):
            q = ("?" + "&".join(f"{k}={v}" for k, v in s["query"].items())) if s.get("query") else ""
            b = f" body {json.dumps(s['body'], ensure_ascii=False)}" if s.get("body") else ""
            out.append(f"#{i} {s['method']} {s['path']}{q}{b} -> {s['result']}")
    return "\n".join(out)


def plan(db, command: str, steps: list[dict]) -> dict | None:
    """The next step from the first provider that gives a usable reply; None when none is on or all fail."""
    system = PLAN.format(ops="\n".join(o["line"] for o in operations()))
    user = _transcript(command, steps)
    for p in llm_service.providers(db):
        step = parse_step(llm_service.call(p, system, user, 1500))
        if step is not None:
            return step
        log.info("command failover", extra={"provider": p["name"]})
    return None


# --- running an operation as the super admin -----------------------------------------------------------------------

def run(method: str, path: str, query: dict, body: dict | None, session_token: str) -> tuple[int, Any]:
    """One request to this API with the super admin's own session cookie (no Origin header: server side)."""
    from starlette.testclient import TestClient

    from ..main import app
    client = TestClient(app, raise_server_exceptions=False, client=("127.0.0.1", 0))
    params = {k: (v if isinstance(v, (str, int, float, bool)) else json.dumps(v)) for k, v in query.items()}
    r = client.request(method, path, params=params or None, json=body if method in WRITE else None,
                       headers={"Cookie": f"dcab_session={session_token}", "Accept": "application/json"})
    try:
        data = r.json()
    except ValueError:
        data = r.text[:500]
    log.info("command step", extra={"method": method, "path_template": _template(method, path),
                                    "status": r.status_code})
    return r.status_code, data


def _template(method: str, path: str) -> str:
    for o in operations():
        if o["method"] == method and o["regex"].match(path):
            return o["path"]
    return "?"


def _short(data: Any, n: int) -> str:
    s = json.dumps(data, ensure_ascii=False, default=str)
    return s if len(s) <= n else s[:n] + " ...(cut)"


def _pretty(data: Any) -> str:
    s = json.dumps(data, ensure_ascii=False, indent=2, default=str)
    return s if len(s) <= SHOW_CHARS else s[:SHOW_CHARS] + "\n...(cut)"


# --- the conversation ------------------------------------------------------------------------------------------------

def _text(t: str) -> dict:
    return {"type": "text", "text": t}


def _out(blocks: list[dict], answer: str) -> dict:
    return {"answer": answer, "topic": "Super admin agent", "suggestions": [], "blocks": blocks}


def _token(user_id: str, command: str, steps: list[dict], step: dict) -> str:
    payload = {"u": user_id, "c": command, "s": steps[-MAX_STEPS_KEPT:], "op": step, "n": time.time()}
    return _link_fernet().encrypt(json.dumps(payload, ensure_ascii=False, default=str).encode()).decode()


def _continue(db, user_id: str, session_token: str, command: str, steps: list[dict],
              blocks: list[dict]) -> dict | None:
    for _ in range(MAX_LOOKUPS + 1):
        step = plan(db, command, steps)
        if step is None:
            if not steps:
                return None  # no provider answered: the normal assistant answers
            blocks.append(_text("The AI provider did not answer. Please try again."))
            return _out(blocks, blocks[-1]["text"])
        if step["action"] == "not_command":
            if not steps:
                return None
            blocks.append(_text("Done."))
            return _out(blocks, "Done.")
        if step["action"] == "done":
            if not steps:
                return None  # nothing was looked up: the answer comes from the database assistant, not the model
            blocks.append({"type": "text", "title": "Agent", "text": step["say"]})
            return _out(blocks, step["say"])
        if not allowed(step["method"], step["path"]):
            steps.append({**step, "result": "refused: not one of the listed operations"})
            continue
        if step["method"] in WRITE:
            card = {"type": "confirm", "title": step["say"] or "Make this change?",
                    "text": f"{step['method']} {step['path']}",
                    "code": json.dumps(step["body"] or {}, ensure_ascii=False, indent=2),
                    "token": _token(user_id, command, steps, step)}
            blocks.append(card)
            return _out(blocks, card["title"])
        status, data = run(step["method"], step["path"], step["query"], None, session_token)
        steps.append({**step, "result": f"status {status}: {_short(data, RESULT_CHARS)}"})
        blocks.append({"type": "data", "title": f"{step['say'] or 'Looked up'} ({step['path']})", "code": _pretty(data)})
    blocks.append(_text("I stopped after several steps. Please make the request more specific."))
    return _out(blocks, blocks[-1]["text"])


def command(db, user, session_token: str | None, message: str) -> dict | None:
    """A super admin's message. None -> answer it as a normal assistant question."""
    if user is None or user.role != "super_admin" or not session_token or not llm_service.providers(db):
        return None
    return _continue(db, user.id, session_token, message, [], [])


def confirm(db, user, session_token: str, token: str) -> dict:
    """Run the confirmed change, then let the agent continue."""
    try:
        payload = json.loads(_link_fernet().decrypt(token.encode(), ttl=TOKEN_TTL).decode())
    except (InvalidToken, ValueError):
        raise AppError("confirm_expired", "This confirmation has expired. Please ask again.", 409) from None
    if payload.get("u") != user.id:
        raise AppError("forbidden", "This confirmation belongs to another account.", 403)
    used = cache.get_or_set(("command-confirm", token[-48:]), TOKEN_TTL, lambda: {"used": False})
    if used["used"]:
        raise AppError("confirm_used", "This change was already confirmed.", 409)
    used["used"] = True
    op = payload["op"]
    if op.get("method") not in WRITE or not allowed(op["method"], op["path"]):
        raise AppError("forbidden", "This operation is not allowed.", 403)
    status, data = run(op["method"], op["path"], op.get("query") or {}, op.get("body") or {}, session_token)
    ok = 200 <= status < 300
    blocks = [{"type": "data", "title": ("Done: " if ok else f"Not done (status {status}): ") + (op.get("say") or
               f"{op['method']} {op['path']}"), "code": _pretty(data)}]
    if not ok and isinstance(data, dict) and isinstance(data.get("error"), dict):
        blocks.append(_text(str(data["error"].get("message") or "The change was refused.")))
    steps = payload.get("s") or []
    steps.append({**op, "result": f"status {status}: {_short(data, RESULT_CHARS)}"})
    out = _continue(db, user.id, session_token, payload.get("c") or "", steps, blocks)
    return out or _out(blocks, blocks[0]["title"])
