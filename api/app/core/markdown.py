"""Safe Markdown (specs/backend/08_website_content.md contract 1).

markdown-it-py (CommonMark, tables on, raw HTML off) renders; nh3 then keeps only an allow-list of
tags and attributes. Links: https:, mailto:, tel: or site-relative ("/..."). Images: only from
/v1/media/ (this API; host adaptation of /api/v1/media/) - any other image is removed.
"""
import re

import nh3
from markdown_it import MarkdownIt

TAGS = {"p", "br", "h2", "h3", "h4", "strong", "em", "ul", "ol", "li", "blockquote", "a", "img", "table", "thead",
        "tbody", "tr", "th", "td", "code", "pre", "hr"}
ATTRIBUTES = {"a": {"href"}, "img": {"src", "alt"}}
MEDIA_PREFIX = "/v1/media/"

_md = MarkdownIt("commonmark", {"html": False, "linkify": False}).enable("table")
_IMG_WITHOUT_SRC = re.compile(r"<img(?![^>]*\ssrc=)[^>]*>")
# Raw HTML is never rendered (html off), but the spec wants dangerous things removed, not shown as
# text: drop script/style/iframe/object blocks with their content, any other tag, and script-like
# URL schemes before rendering.
_BLOCKS = re.compile(r"<(script|style|iframe|object|embed|noscript)\b.*?(</\1\s*>|$)", re.I | re.S)
_TAGS = re.compile(r"</?[a-zA-Z][^<>]*>")
_SCHEMES = re.compile(r"(?i)(\]\(\s*|\]:\s*)(javascript|vbscript|data)\s*:")


def _preclean(text: str) -> str:
    text = _BLOCKS.sub("", text)
    text = _TAGS.sub("", text)
    return _SCHEMES.sub(r"\1", text)


def _attribute_filter(tag: str, attr: str, value: str):
    v = value.strip()
    if tag == "a" and attr == "href":
        low = v.lower()
        if low.startswith(("https:", "mailto:", "tel:")) or (v.startswith("/") and not v.startswith("//")):
            return v
        return None
    if tag == "img" and attr == "src":
        return v if v.startswith(MEDIA_PREFIX) and ".." not in v else None
    return value


def render(markdown_text: str | None) -> str:
    html = _md.render(_preclean(markdown_text or ""))
    clean = nh3.clean(html, tags=TAGS, attributes=ATTRIBUTES, url_schemes={"https", "mailto", "tel"},
                      attribute_filter=_attribute_filter, link_rel="noopener noreferrer", strip_comments=True,
                      clean_content_tags={"script", "style"})
    return _IMG_WITHOUT_SRC.sub("", clean)
