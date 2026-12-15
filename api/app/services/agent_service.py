"""BE-16 assistant agent (specs/backend/16_assistant_agent.md): every answer is built from database rows.

Topics: leadership, committees, membership types and fees, member directory, how to apply, events,
training, publications and partners; BE-19 adds the website's own information: about pages, news and
notices, the partner organizations (CAB, BITPFC) and contact details. Each builder returns the plain-text answer and UI blocks (text,
cards, actions) made from the same rows. No model writes any of this text; an AI provider may only pick
which topic a question is about (llm_service.classify). BE-23: facts() joins these answers for the AI-written
answer to a question that fits no topic."""
import re
import unicodedata

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core.money import format_taka
from ..core.pagination import like_contains
from ..core.timeutil import DHAKA

# topic id -> (label, description for the classifier, keywords: lower-case, prefix match on words)
TOPICS: dict[str, tuple[str, str, list[str]]] = {
    "leadership": ("Leadership", "who leads DCAB: president, vice presidents, secretaries, executive leaders",
                   ["leader", "leadership", "president", "secretar", "chairman", "chairperson", "vice", "treasurer",
                    "executive", "নেতৃত্ব", "সভাপতি", "সম্পাদক", "নেতা"]),
    "committees": ("Committees", "DCAB committees, sub committees and divisional committees",
                   ["committee", "panel", "subcommittee", "কমিটি"]),
    "fees": ("Membership types and fees", "membership types, categories, fees, prices, free registration, benefits",
             ["fee", "fees", "cost", "price", "charge", "type", "category", "categories", "plan", "free", "benefit",
              "ফি", "চাঁদা", "ধরন", "ক্যাটাগরি", "খরচ"]),
    "apply": ("How to apply", "how to apply or register as a member, required documents, joining DCAB",
              ["apply", "application", "join", "register", "registration", "signup", "enrol", "enroll", "become",
               "document", "আবেদন", "নিবন্ধন", "যোগ"]),
    "events": ("Events", "upcoming events, seminars, conferences, workshops, webinars",
               ["event", "seminar", "conference", "workshop", "webinar", "agm", "meetup", "summit", "ইভেন্ট",
                "অনুষ্ঠান", "সেমিনার"]),
    "training": ("Training", "training courses, classes, certification, CPD",
                 ["training", "course", "class", "certification", "cpd", "learn", "প্রশিক্ষণ", "কোর্স"]),
    "publications": ("Publications", "journals, magazines, reports and newsletters published by DCAB",
                     ["publication", "journal", "magazine", "report", "newsletter", "প্রকাশনা", "জার্নাল"]),
    "partners": ("Partners", "partners and sponsors of DCAB",
                 ["partner", "sponsor", "অংশীদার", "স্পনসর"]),
    "directory": ("Member directory", "how many members DCAB has, the member list, finding a member by name or company",
                  ["directory", "find", "search", "who", "member$", "members$", "many", "count", "total",
                   "ডিরেক্টরি", "খুঁজ", "সদস্য$", "সদস্যরা$", "সদস্যদের$", "কতজন"]),
    # BE-19 website information
    "organizations": ("CAB and BITPFC", "the partner organizations Cloud Association of Bangladesh (CAB) and "
                      "Bangladesh ICT Professional Friends Club (BITPFC)",
                      ["cab", "bitpfc", "cloud", "club", "friends"]),
    "about": ("About DCAB", "what DCAB is: the association, its mission, vision, objectives and history",
              ["about", "mission", "vision", "history", "objective", "goal", "purpose", "সম্পর্কে", "লক্ষ্য",
               "উদ্দেশ্য", "ইতিহাস"]),
    "news": ("News and notices", "latest news, notices, announcements and updates published on the website",
             ["news", "notice", "announce", "update", "latest", "circular", "খবর", "নোটিশ", "ঘোষণা", "সংবাদ"]),
    "contact": ("Contact", "how to contact DCAB: email, phone, office address, office hours, social media",
                ["contact", "email", "phone", "address", "facebook", "linkedin", "যোগাযোগ", "ঠিকানা", "ফোন",
                 "ইমেইল"]),
}
STAFF_SOURCE_TOPIC = {"membership_fees": "fees", "upcoming_events": "events"}
SITE = {"leadership": "/leadership", "committees": "/committees", "fees": "/membership", "apply": "/apply",
        "events": "/events", "training": "/training", "publications": "/publications", "partners": "/partners",
        "directory": "/directory", "about": "/about", "news": "/news", "organizations": "/partners",
        "contact": "/contact"}
DOC_LABELS = {"photo": "Photo", "national_id": "National ID", "passport": "Passport", "student_id": "Student ID",
              "employment_proof": "Employment proof", "academic_certificate": "Academic certificate",
              "trade_license": "Trade licence", "recommendation_letter": "Recommendation letter", "other": "Other"}
DIRECTORY_STOP = {"find", "search", "who", "is", "the", "a", "an", "of", "in", "at", "from", "for", "me", "please",
                  "show", "directory", "member", "members", "any", "named", "called", "list", "there", "dcab",
                  "about", "with", "and", "works", "work", "working", "someone", "somebody", "anyone", "person",
                  "people", "can", "you", "are", "does", "ডিরেক্টরি", "সদস্য", "how", "many", "right", "now",
                  "total", "count", "give", "all", "what", "current", "currently", "today", "active", "has",
                  "have", "number", "your", "its", "our", "আছে", "আছেন", "কত", "কতজন", "মোট", "তালিকা", "দিন",
                  "এখন", "বর্তমানে", "কি", "কী", "সদস্যরা", "সদস্যদের", "name", "names", "their", "them",
                  "those", "these", "everyone", "নাম", "তাদের"}
# words asking for the members themselves (a list of names), not their number
LIST_WORDS = {"list", "names", "name", "show", "all", "who", "them", "everyone", "তালিকা", "নাম", "কারা"}
MAX_CARDS = 6
MAX_NAMES = 20
NO_MATCH = "No member in the public directory matches"


def label(topic: str) -> str:
    return TOPICS[topic][0]


def classifier_topics() -> dict[str, str]:
    return {k: v[1] for k, v in TOPICS.items()}


def _abs(base: str, url: str | None) -> str | None:
    return None if not url else (f"{base.rstrip('/')}{url}" if url.startswith("/v1/") else url)


def _text(t: str) -> dict:
    return {"type": "text", "text": t}


def _cards(items: list[dict], title: str | None = None) -> dict:
    return {"type": "cards", "title": title, "items": items[:MAX_CARDS]}


def _actions(*acts: tuple[str, str, str]) -> dict:
    return {"type": "actions", "actions": [{"label": a, "kind": k, "value": v} for a, k, v in acts]}


def _more(topic: str) -> tuple[str, str, str]:
    return (f"Open {label(topic).lower()} page", "link", SITE[topic])


def _date(d) -> str:
    return f"{d.day} {d:%b %Y}"


# --- builders: (answer text, blocks) ---------------------------------------------------------------------------------

def leadership(db: Session, base: str, query: str = "") -> tuple[str, list]:
    from .committee_service import leadership as rows_of
    rows = rows_of(db)
    if not rows:
        return "The leadership list is not published yet.", [_text("The leadership list is not published yet.")]
    answer = "DCAB leadership: " + "; ".join(f"{r['position_label']}: {r['full_name']}" for r in rows[:8]) + "."
    cards = [{"title": r["full_name"], "subtitle": r["position_label"], "body": r["designation"],
              "image": _abs(base, r["photo_url"]), "href": "/leadership"} for r in rows]
    return answer, [_text(answer), _cards(cards), _actions(_more("leadership"), ("Committees", "ask", "Committees"))]


def committees(db: Session, base: str, query: str = "") -> tuple[str, list]:
    from .committee_service import public_committees
    rows = public_committees(db)
    if not rows:
        return "No committees are published yet.", [_text("No committees are published yet.")]
    answer = "DCAB committees: " + "; ".join(r["name"] for r in rows) + "."
    cards = [{"title": r["name"], "subtitle": (r["kind"] or "").replace("_", " ").capitalize() +
              (f" · {r['division'].capitalize()}" if r["division"] else ""), "body": r["description"],
              "href": "/committees"} for r in rows]
    return answer, [_text(answer), _cards(cards), _actions(_more("committees"), ("Leadership", "ask", "Leadership"))]


def _fee_of(r) -> str:
    if not r["payment_required"] or not r["fee_poisha"]:
        return "Free registration"
    return f"{format_taka(int(r['fee_poisha']))} {'one time' if r['billing_period'] == 'one_time' else 'per year'}"


def _categories(db: Session):
    return db.execute(text("""SELECT code, name, eligibility_note, fee_poisha, payment_required, billing_period,
                                     required_document_kinds, benefits
                              FROM dcab.membership_categories WHERE is_active ORDER BY sort_order, name""")).mappings().all()


def fees(db: Session, base: str, query: str = "") -> tuple[str, list]:
    rows = _categories(db)
    if not rows:
        return "Membership types are not published right now.", [_text("Membership types are not published right now.")]
    answer = "Membership types and fees: " + "; ".join(f"{r['name']}: {_fee_of(r)}" for r in rows) + "."
    cards = [{"title": r["name"], "badge": _fee_of(r), "subtitle": r["eligibility_note"],
              "body": " · ".join(str(b) for b in (r["benefits"] or [])[:3]) or None, "href": "/membership",
              "action": {"label": "Apply for this", "kind": "apply", "value": r["code"]}} for r in rows]
    return answer, [_text(answer), _cards(cards), _actions(("Apply here in the chat", "apply", ""), _more("fees"))]


def apply(db: Session, base: str, query: str = "") -> tuple[str, list]:
    rows = _categories(db)
    staff = db.execute(text("""SELECT answer FROM dcab.assistant_answers WHERE is_active AND answer_source = 'static'
                               AND keywords && ARRAY['apply', 'application']::text[]
                               ORDER BY display_order LIMIT 1""")).scalar_one_or_none()
    steps = ("How to apply: 1. Create an account and confirm your email. 2. Choose a membership type and fill in "
             "your details. 3. Upload the documents your type asks for. 4. Submit; the eligibility check runs at "
             "once. 5. Pay the fee online if your type has one (free types skip this). 6. An admin reviews it and "
             "you get an email when you are approved.")
    docs = "; ".join(f"{r['name']} ({_fee_of(r)}): " + ", ".join(DOC_LABELS.get(k, k) for k in
                                                                    (r["required_document_kinds"] or []))
                     for r in rows)
    answer = steps + (f" Documents by type: {docs}." if docs else "")
    blocks = [_text(staff)] if staff else []
    blocks += [_text(steps),
               _cards([{"title": r["name"], "badge": _fee_of(r),
                        "body": "Documents: " + (", ".join(DOC_LABELS.get(k, k) for k in
                                                           (r["required_document_kinds"] or [])) or "none"),
                        "action": {"label": "Apply for this", "kind": "apply", "value": r["code"]}} for r in rows],
                      "Documents by membership type"),
               _actions(("Start my application here", "apply", ""), ("Open the apply page", "link", "/apply"))]
    return answer, blocks


def events(db: Session, base: str, query: str = "") -> tuple[str, list]:
    from .event_service import event_out, public_list
    rows, total = public_list(db, when="upcoming", kind=None, page=1, limit=MAX_CARDS)
    if not rows:
        return "There are no upcoming events right now.", [_text("There are no upcoming events right now."),
                                                            _actions(_more("events"))]
    evs = [event_out(r, base) for r in rows]

    def where(e):
        return "Online" if e["mode"] == "online" else (e["city"] or e["venue_name"] or "")
    answer = "Upcoming events: " + "; ".join(
        f"{e['title']} on {_date(e['starts_at'].astimezone(DHAKA))}" + (f" ({where(e)})" if where(e) else "")
        for e in evs) + "."
    cards = [{"title": e["title"], "subtitle": f"{_date(e['starts_at'].astimezone(DHAKA))}"
              + (f" · {where(e)}" if where(e) else ""), "body": e["summary"], "badge": e["fee_display"],
              "image": _abs(base, e.get("cover_url")), "href": "/events"} for e in evs]
    return answer, [_text(answer), _cards(cards), _actions(_more("events"))]


def training(db: Session, base: str, query: str = "") -> tuple[str, list]:
    from .training_service import course_out, public_list
    rows, total = public_list(db, when="upcoming", page=1, limit=MAX_CARDS)
    if not rows:
        return "There are no upcoming training courses right now.", [
            _text("There are no upcoming training courses right now."), _actions(_more("training"))]
    cs = [course_out(r, base) for r in rows]
    answer = "Training courses: " + "; ".join(
        c["title"] + (f" from {_date(c['starts_on'])}" if c["starts_on"] else "") for c in cs) + "."
    cards = [{"title": c["title"], "subtitle": " · ".join(x for x in (
        _date(c["starts_on"]) if c["starts_on"] else None, c["duration_text"], c["mode"].replace("_", " ")) if x),
        "body": c["summary"], "badge": c["fee_display"], "image": _abs(base, c.get("cover_url")), "href": "/training"}
        for c in cs]
    return answer, [_text(answer), _cards(cards), _actions(_more("training"))]


def publications(db: Session, base: str, query: str = "") -> tuple[str, list]:
    from .publication_service import public_list
    rows = public_list(db)
    if not rows:
        return "No publications are published yet.", [_text("No publications are published yet.")]
    answer = "Publications: " + "; ".join(r["title"] + (f" ({r['issue_label']})" if r["issue_label"] else "")
                                         for r in rows[:8]) + "."
    cards = [{"title": r["title"], "subtitle": " · ".join(x for x in (r["kind"].capitalize(), r["issue_label"]) if x),
              "badge": "Members only" if r["access"] == "members_only" else None, "image": _abs(base, r["cover_url"]),
              "href": _abs(base, r["pdf_url"])} for r in rows]
    return answer, [_text(answer), _cards(cards), _actions(_more("publications"))]


def partners(db: Session, base: str, query: str = "") -> tuple[str, list]:
    from .partner_service import public
    rows = public(db)
    orgs = db.execute(text("""SELECT slug, name FROM dcab.partner_organizations WHERE status = 'published'
                              ORDER BY name""")).mappings().all()
    if not rows and not orgs:
        return "No partners are published yet.", [_text("No partners are published yet.")]
    names = [r["name"] for r in rows] + [o["name"] for o in orgs]
    answer = "DCAB partners: " + "; ".join(names) + "."
    cards = [{"title": o["name"], "subtitle": "Partner organization", "href": f"/{o['slug']}"} for o in orgs]
    cards += [{"title": r["name"], "subtitle": (r["tier"] or "").capitalize() or None, "image": _abs(base, r["logo_url"]),
               "href": r["website_url"] or "/partners"} for r in rows]
    return answer, [_text(answer), _cards(cards), _actions(_more("partners"))]


def directory_query(question: str) -> str:
    from .assistant_service import words
    kws = TOPICS["directory"][2]
    from .assistant_service import matches
    rest = [w for w in words(question) if w not in DIRECTORY_STOP and not any(matches(k, w) for k in kws)
            and len(w) >= 3]
    return " ".join(rest)[:60]


def directory(db: Session, base: str, query: str = "") -> tuple[str, list]:
    from .member_service import photo_url
    total = db.execute(text("SELECT count(*) FROM dcab.member_directory_v")).scalar_one()
    if query:
        # every word must match one of the columns ("Rahman Dhaka": a Rahman in Dhaka)
        terms = unicodedata.normalize("NFC", query).split()[:4]
        params = {f"l{i}": like_contains(t) for i, t in enumerate(terms)}
        where = " AND ".join(f"(full_name ILIKE :l{i} ESCAPE '\\' OR organization ILIKE :l{i} ESCAPE '\\' "
                             f"OR profession ILIKE :l{i} ESCAPE '\\' OR city ILIKE :l{i} ESCAPE '\\')"
                             for i in range(len(terms)))
        rows = db.execute(text(f"""SELECT id, full_name, profession, organization, designation, city, category_name,
                                          photo_storage_key
                                   FROM dcab.member_directory_v WHERE {where}
                                   ORDER BY full_name, id LIMIT :n"""), {**params, "n": MAX_CARDS}).mappings().all()
        if not rows:
            answer = f'{NO_MATCH} "{query}". The directory lists {total} members.'
            return answer, [_text(answer), _actions(_more("directory"))]
        answer = f'Members matching "{query}": ' + "; ".join(
            r["full_name"] + (f" ({r['organization']})" if r["organization"] else "") for r in rows) + "."
        cards = [{"title": r["full_name"], "subtitle": " · ".join(x for x in (r["designation"], r["organization"]) if x)
                  or None, "body": " · ".join(x for x in (r["profession"], r["city"]) if x) or None,
                  "badge": r["category_name"], "image": photo_url(r["id"], r["photo_storage_key"], base),
                  "href": "/directory"} for r in rows]
        return answer, [_text(answer), _cards(cards), _actions(_more("directory"))]
    by = db.execute(text("""SELECT category_name, count(*) AS n FROM dcab.member_directory_v
                            GROUP BY category_name ORDER BY count(*) DESC, category_name""")).mappings().all()
    # the same count as "Verified members" on the home page: every active member (counts only)
    active = db.execute(text("SELECT count(*) FROM dcab.members WHERE status = 'active'")).scalar_one()
    answer = (f"DCAB has {active} active members."
              + (f" The public member directory lists {total} of them" + (": " + "; ".join(
                  f"{r['category_name']}: {r['n']}" for r in by) if by else "") + "." if total else "")
              + " Ask me to find a member by name, organization, profession or city.")
    cards = [{"title": r["category_name"], "badge": str(r["n"]), "href": "/directory"} for r in by]
    return answer, [_text(answer)] + ([_cards(cards)] if cards else []) + [_actions(_more("directory"))]


def wants_list(ws: list[str]) -> bool:
    return any(w in LIST_WORDS for w in ws)


def directory_list(db: Session, base: str, query: str = "") -> tuple[str, list]:
    """The members by name: only those in the public directory (the others chose not to be listed)."""
    from .member_service import photo_url
    active = db.execute(text("SELECT count(*) FROM dcab.members WHERE status = 'active'")).scalar_one()
    rows = db.execute(text("""SELECT id, full_name, profession, organization, designation, city, category_name,
                                     photo_storage_key FROM dcab.member_directory_v
                              ORDER BY full_name, id""")).mappings().all()
    if not rows:
        answer = f"DCAB has {active} active members; none of them is listed in the public member directory yet."
        return answer, [_text(answer)]
    names = "; ".join(r["full_name"] + (f" ({r['organization']})" if r["organization"] else "") for r in rows[:MAX_NAMES])
    more = f"; and {len(rows) - MAX_NAMES} more on the directory page" if len(rows) > MAX_NAMES else ""
    hidden = active - len(rows)
    answer = (f"Members in the public directory ({len(rows)} of {active} active): {names}{more}."
              + (f" The other {hidden} are not listed publicly." if hidden > 0 else ""))
    cards = [{"title": r["full_name"], "subtitle": " · ".join(x for x in (r["designation"], r["organization"]) if x)
              or None, "body": " · ".join(x for x in (r["profession"], r["city"]) if x) or None,
              "badge": r["category_name"], "image": photo_url(r["id"], r["photo_storage_key"], base),
              "href": "/directory"} for r in rows]
    return answer, [_text(answer), _cards(cards), _actions(_more("directory"))]


# --- BE-19 website information ---------------------------------------------------------------------------------------

MD_MARKS = re.compile(r"!\[[^\]]*\]\([^)]*\)|[#>*_`|~]+|\[([^\]]*)\]\([^)]*\)")


def _plain(md: str | None, limit: int = 400) -> str:
    """The start of a Markdown text as plain words (links keep their text)."""
    t = MD_MARKS.sub(lambda m: m.group(1) or " ", md or "")
    t = " ".join(t.split())
    return t if len(t) <= limit else t[:limit].rsplit(" ", 1)[0] + " ..."


def about(db: Session, base: str, query: str = "") -> tuple[str, list]:
    rows = db.execute(text("""SELECT slug, title, summary, body_markdown FROM dcab.page_public_v
                              ORDER BY (slug = 'about') DESC, title""")).mappings().all()
    if not rows:
        return "The About page is not published yet.", [_text("The About page is not published yet.")]
    first = rows[0]
    answer = f"{first['title']}: {first['summary'] or _plain(first['body_markdown'])}"
    cards = [{"title": r["title"], "body": r["summary"] or _plain(r["body_markdown"], 160),
              "href": "/about" if r["slug"] == "about" else None} for r in rows]
    return answer, [_text(answer), _cards(cards), _actions(_more("about"), ("Leadership", "ask", "Leadership"))]


def news(db: Session, base: str, query: str = "") -> tuple[str, list]:
    from .post_service import public_list
    rows, _ = public_list(db, kind=None, page=1, limit=MAX_CARDS)
    if not rows:
        return "No news or notices are published right now.", [_text("No news or notices are published right now.")]
    answer = "Latest news and notices: " + "; ".join(
        f"{r['title']} ({_date(r['published_at'].astimezone(DHAKA))})" for r in rows) + "."
    cards = [{"title": r["title"], "subtitle": r["kind"].capitalize() + " · " + _date(r["published_at"].astimezone(DHAKA)),
              "body": r["summary"], "image": _abs(base, r["poster_url"]), "badge": "Pinned" if r["is_pinned"] else None,
              "href": r["link_url"] or f"/news/{r['slug']}"} for r in rows]
    return answer, [_text(answer), _cards(cards), _actions(_more("news"))]


def organizations(db: Session, base: str, query: str = "") -> tuple[str, list]:
    rows = db.execute(text("""SELECT slug, name, short_text, website_url FROM dcab.partner_organization_public_v
                              ORDER BY name""")).mappings().all()
    if not rows:
        return "No partner organizations are published yet.", [_text("No partner organizations are published yet.")]
    # the organization the question names (its short name, or a distinctive word of its name); else both
    from .assistant_service import words
    asked = set(words(query or ""))
    common = {"association", "bangladesh", "of", "the", "and", "ict"}
    pick = [r for r in rows if r["slug"] in asked
            or asked & ({w for w in words(r["name"]) if w not in common})] or rows
    answer = " ".join(f"{r['name']}: {_plain(r['short_text'], 300)}" for r in pick)
    cards = [{"title": r["name"], "subtitle": "Partner organization of DCAB", "body": _plain(r["short_text"], 160),
              "href": f"/{r['slug']}"} for r in pick]
    return answer, [_text(answer), _cards(cards), _actions(_more("partners"))]


def contact(db: Session, base: str, query: str = "") -> tuple[str, list]:
    from .settings_service import public
    s = public(db)
    c = s.get("contact") if isinstance(s.get("contact"), dict) else {}
    # as the Contact page: the contact.<field> setting first, then the older "contact" object
    lines = [(lbl, s.get(f"contact.{k}") or c.get(k)) for lbl, k in (
        ("Email", "email"), ("Phone", "phone"), ("Address", "address"), ("Office hours", "office_hours"))]
    lines = [(lbl, v) for lbl, v in lines if v]
    social = dict(s.get("social")) if isinstance(s.get("social"), dict) else {}
    social.update({k[7:-4]: v for k, v in s.items() if re.fullmatch(r"social\.[a-z0-9_]+_url", k) and v})
    answer = ("Contact DCAB: " + "; ".join(f"{lbl}: {v}" for lbl, v in lines) + "." if lines
              else "You can reach DCAB through the Contact page.")
    acts = [_more("contact")] + [(k.capitalize(), "link", v) for k, v in social.items() if isinstance(v, str) and v]
    return answer, [_text(answer), _actions(*acts)]


BUILDERS = {"leadership": leadership, "committees": committees, "fees": fees, "apply": apply, "events": events,
            "training": training, "publications": publications, "partners": partners, "directory": directory,
            "about": about, "news": news, "organizations": organizations, "contact": contact}


def answer(db: Session, topic: str, base: str, query: str = "") -> tuple[str, list]:
    return BUILDERS[topic](db, base, query)


FACT_TOPICS = ("about", "leadership", "committees", "fees", "apply", "events", "training", "publications",
               "partners", "organizations", "news", "contact", "directory")
MAX_FACTS = 12000


def facts(db: Session, base: str) -> str:
    """BE-23: DCAB's facts for the AI-written answer: each topic's plain-text answer from the database."""
    parts = []
    for t in FACT_TOPICS:
        out, _ = BUILDERS[t](db, base, "")
        parts.append(f"[{label(t)}] {out[:1500]}")
    parts.append("[Member benefits] " + benefits_text(db)[:1500])
    return "\n".join(parts)[:MAX_FACTS]


def benefits_text(db: Session) -> str:
    """BE-23: what members get, from the membership types and the home page's member benefits setting."""
    from .settings_service import public
    by_type = [f"{r['name']}: " + ", ".join(str(b) for b in r["benefits"]) for r in _categories(db) if r["benefits"]]
    home = public(db).get("home.member_benefits")
    general = [f"{b.get('title')} ({b.get('text')})" if b.get("text") else str(b.get("title"))
               for b in (home if isinstance(home, list) else []) if isinstance(b, dict) and b.get("title")]
    out = ("All members: " + "; ".join(general) + ". " if general else "") + "; ".join(by_type)
    return out or "Not published."


def topic_of_label(name: str | None) -> str | None:
    return next((k for k, v in TOPICS.items() if v[0] == name), None)


def fallback_blocks(text_: str) -> list:
    return [_text(text_)]  # one short line, no list of buttons
