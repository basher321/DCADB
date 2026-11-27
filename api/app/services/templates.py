"""Jinja2 environment for emails and SMS (specs/backend/09_notifications_messages.md): autoescape on
for HTML, StrictUndefined so a missing variable fails instead of sending a broken message."""
import pathlib
from functools import lru_cache

from jinja2 import Environment, FileSystemLoader, StrictUndefined, TemplateNotFound, select_autoescape
from markupsafe import Markup, escape

TEMPLATE_DIR = pathlib.Path(__file__).resolve().parent.parent / "templates"


class TemplateMissing(Exception):
    pass


def _paragraphs(text) -> Markup:
    """Escape plain text and turn blank-line-separated blocks into <p> (single newlines -> <br>)."""
    blocks = [b.strip() for b in str(text or "").replace("\r\n", "\n").split("\n\n") if b.strip()]
    return Markup("\n".join(
        '<p style="margin:0 0 14px 0;">' + "<br>".join(str(escape(line)) for line in b.split("\n")) + "</p>"
        for b in blocks))


@lru_cache(maxsize=1)
def env() -> Environment:
    e = Environment(loader=FileSystemLoader(str(TEMPLATE_DIR)), undefined=StrictUndefined,
                    autoescape=select_autoescape(enabled_extensions=("html",), default_for_string=False),
                    keep_trailing_newline=False)
    e.filters["paragraphs"] = _paragraphs
    return e


def render_email(key: str, variables: dict) -> tuple[str, str, str]:
    """(subject, text, html). Raises TemplateMissing or a Jinja error."""
    try:
        subject = env().get_template(f"email/{key}.subject.txt").render(**variables).strip()
        text = env().get_template(f"email/{key}.txt").render(**variables)
        html = env().get_template(f"email/{key}.html").render(**variables)
    except TemplateNotFound:
        raise TemplateMissing(f"template missing: {key}") from None
    return " ".join(subject.split())[:200], text, html


def render_sms(key: str, variables: dict) -> str:
    try:
        return env().get_template(f"sms/{key}.txt").render(**variables).strip()
    except TemplateNotFound:
        raise TemplateMissing(f"template missing: sms/{key}") from None
