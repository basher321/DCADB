"""JSON log lines on stdout with secrets redacted (specs/api/04_foundation.md).

Every line: time (UTC ISO), level, logger, message, request_id, plus request fields
(method, path, status, duration_ms). Values of keys like password/token/secret/cookie/
authorization/database_url, and connection strings or bearer tokens inside text, become
"[redacted]". Query strings are never logged (only the path).
"""
import json
import logging
import re
import sys
from datetime import datetime, timezone

from .request_id import current_request_id

SENSITIVE_KEY = re.compile(r"password|passwd|token|secret|cookie|authorization|database_url|api_key|store_pass"
                           r"|link_enc|dcab_session",
                           re.IGNORECASE)
SENSITIVE_TEXT = [
    re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s/@:]+:[^\s/@]+@\S+", re.IGNORECASE),  # scheme://user:pw@host...
    re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]+"),
    re.compile(r"(?i)\b(password|passwd|pwd|token|secret|cookie|authorization)\s*[=:]\s*\S+"),
    re.compile(r"\$argon2id\$\S+"),
]
STANDARD = set(vars(logging.makeLogRecord({}))) | {"message", "asctime"}
REDACTED = "[redacted]"


def redact_text(text: str) -> str:
    for pattern in SENSITIVE_TEXT:
        text = pattern.sub(REDACTED, text)
    return text


def _clean(value, key: str = ""):
    if key and SENSITIVE_KEY.search(key):
        return REDACTED
    if isinstance(value, dict):
        return {k: _clean(v, str(k)) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(v) for v in value]
    if isinstance(value, str):
        return redact_text(value)
    if value is None or isinstance(value, (int, float, bool)):
        return value
    return redact_text(str(value))


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        out = {
            "time": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_text(record.getMessage()),
            "request_id": current_request_id(),
        }
        for k, v in vars(record).items():
            if k not in STANDARD and not k.startswith("_"):
                out[k] = _clean(v, k)
        if record.exc_info:
            out["stack"] = redact_text(self.formatException(record.exc_info))
        return json.dumps(out, default=str)


def setup(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)
    for noisy in ("uvicorn.access",):
        logging.getLogger(noisy).handlers[:] = []
