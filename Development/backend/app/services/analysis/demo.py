"""Demo analysis service: lease text -> clauses -> topic -> rule engine -> frontend shape.

Pipeline (all pure Python, no database, no S3, no GPU):

    split_clean()            language_stream/split.py    split the text into clauses
    classify()               language_stream/classifier.py trained model if configured, else keyword baseline
    Engine.evaluate()        rules_engine/               check the clause against the written rules
    -> dict shaped like the frontend `Analysis` type (Development/frontend/lib/types.ts)

The keyword baseline is the fallback when no trained model is configured (CLAUSE_MODEL_PATH).
All rules are still `draft`, so results are labelled as such in the `sources` and `reason` fields.
"""
from __future__ import annotations

import re
import uuid
from datetime import date, datetime, timezone
from typing import Any

from language_stream.classifier import KEYWORD_NAME, classifier_name, classify as _classify
from language_stream.split import split_clean
from language_stream.action_list import extract as extract_actions
from rules_engine import ClauseInput, Engine, LeaseContext

CLASSIFIER_NAME = KEYWORD_NAME  # name used when no trained model is loaded

# Classifier topic -> topic name used by rules in rules_engine/rules/rules.yaml
RULE_TOPIC = {"deposit": "deposit", "termination": "termination", "access": "access",
              "rent_review": "rent_review"}

# The keyword baseline is weak (it counts the word "notice" in almost every clause), so each rule
# topic can ALSO be reached by its own trigger words. A clause may therefore be checked against
# more than one rule topic; the most serious result wins.
TRIGGERS = {
    "deposit": re.compile(r"\bdeposit\b", re.I),
    "access": re.compile(r"\b(?:enter|entry|inspect|inspection)\b", re.I),
    "termination": re.compile(r"\b(?:terminat\w*|end the tenancy|ending the tenancy)\b", re.I),
    "rent_review": re.compile(
        r"\brent\b[^.]{0,60}\b(?:review|reviewed|revised|revision|increase|increased)\b"
        r"|\b(?:review|revise|revision|increase)\w*\b[^.]{0,40}\brent\b", re.I),
}
SEVERITY = {"breaks_law": 3, "against_guidance": 2, "needs_review": 1, "looks_fine": 0}


def rule_topics(text: str, classifier_topic: str) -> list[str]:
    topics = []
    if classifier_topic in RULE_TOPIC:
        topics.append(RULE_TOPIC[classifier_topic])
    topics += [t for t, rx in TRIGGERS.items() if rx.search(text) and t not in topics]
    return topics


TITLES = {
    "deposit": "Deposit", "notice_period": "Notice period", "rent_review": "Rent review",
    "termination": "Termination", "repairs": "Repairs", "access": "Landlord access",
    "fees": "Fees and charges", "waiver": "Waiver", "other": "General clause",
}

_engine: Engine | None = None


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        # include_drafts=True: every rule is still `draft` (not legally verified). Demo only.
        _engine = Engine(include_drafts=True)
    return _engine


def classify(text: str) -> tuple[str, str]:
    """Return (topic, classifier_name): the trained model if CLAUSE_MODEL_PATH is set, else the keyword baseline."""
    return _classify(text)


# ---- lease-level facts (optional; None when not found) -------------------------------------
_EURO = r"(?:€|EUR\s?)\s?(\d{1,3}(?:[,.]\d{3})+|\d+)(?:[.,](\d{1,2})(?!\d))?"
_RENT_BEFORE = re.compile(r"\bmonthly\s+rent\b[^€\n]{0,40}" + _EURO, re.I)
_RENT_AFTER = re.compile(
    r"\brent\b[^€\n]{0,60}" + _EURO + r"[^\n]{0,30}?(?:per month|monthly|a month|each month|/\s?month|pcm)",
    re.I,
)
_DEPOSIT = re.compile(r"\bdeposit\b[^€\n]{0,60}" + _EURO, re.I)

_MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}
_DATE_TOKEN = (
    r"(?:\d{1,2}[/-]\d{1,2}[/-]\d{2,4}"
    r"|\d{4}-\d{1,2}-\d{1,2}"
    r"|\d{1,2}(?:st|nd|rd|th)?\s+(?:of\s+)?(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+\d{4})"
)
_START_DATE = re.compile(
    r"(?:commenc(?:e|es|ing|ement(?:\s+date)?)|begin(?:s|ning)?|start(?:s|ing|\s+date)?|tenancy\s+(?:begins|starts|commences))\s*(?:on|:|from)?\s*(" + _DATE_TOKEN + r")",
    re.I,
)
_END_DATE = re.compile(
    r"(?:end(?:s|ing|\s+date)?|expir(?:e|es|ing|y)|terminat(?:e|es|ing)|until|to)\s*(?:on|:)?\s*(" + _DATE_TOKEN + r")",
    re.I,
)
_TERM_EXPLICIT = re.compile(
    r"(?:fixed\s+term|term\s+of|period\s+of|duration\s+of|for\s+a\s+term\s+of)\s+(\d{1,2})\s*(months?|years?)",
    re.I,
)


def _cents(match: re.Match | None) -> int | None:
    if not match:
        return None
    euros = int(re.sub(r"[,.]", "", match.group(1)))
    cents = int((match.group(2) or "0").ljust(2, "0"))
    return euros * 100 + cents


def _parse_date(raw: str) -> date | None:
    s = raw.strip()
    m = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})$", s)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    m = re.match(r"^(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})$", s)
    if m:
        day, month, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if year < 100:
            year += 2000
        try:
            return date(year, month, day)
        except ValueError:
            return None
    m = re.match(r"^(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?([A-Za-z]+)\s+(\d{4})$", s)
    if m:
        month = _MONTHS.get(m.group(2).lower())
        if month:
            try:
                return date(int(m.group(3)), month, int(m.group(1)))
            except ValueError:
                return None
    return None


def lease_facts(text: str) -> dict[str, Any]:
    rent_match = _RENT_BEFORE.search(text) or _RENT_AFTER.search(text)

    start_date: date | None = None
    end_date: date | None = None
    m_start = _START_DATE.search(text)
    if m_start:
        start_date = _parse_date(m_start.group(1))
        m_end = _END_DATE.search(text[m_start.end():m_start.end() + 120])
        if m_end:
            end_date = _parse_date(m_end.group(1))

    term_months: int | None = None
    m_term = _TERM_EXPLICIT.search(text)
    if m_term:
        n = int(m_term.group(1))
        term_months = n * 12 if m_term.group(2).lower().startswith("year") else n
    elif start_date and end_date and end_date > start_date:
        months = (end_date.year - start_date.year) * 12 + (end_date.month - start_date.month)
        if months > 0:
            term_months = months

    return {
        "monthly_rent_cents": _cents(rent_match),
        "deposit_cents": _cents(_DEPOSIT.search(text)),
        "tenancy_start": start_date.isoformat() if start_date else None,
        "term_months": term_months,
    }


# ---- clause conversion ---------------------------------------------------------------------
_NUMBER = re.compile(r"^\s*(?:clause\s+)?(\d+(?:\.\d+)*)", re.I)


def _number(text: str, idx: int) -> str:
    m = _NUMBER.match(text)
    return m.group(1) if m else str(idx + 1)


def _sources(citation: dict | None, basis: str | None, status: str | None) -> list[dict[str, Any]]:
    if not citation:
        return []
    notes = []
    if citation.get("section") in (None, "TO VERIFY"):
        notes.append("Section number still to be verified")
    if status != "verified":
        notes.append("Draft rule: not yet checked by a legal reviewer")
    return [{
        "kind": "RTB guidance" if basis == "guidance" else "Law",
        "title": f"{citation.get('name', 'Source')} ({citation.get('act', '')})".replace(" ()", ""),
        "url": citation.get("url"),
        "note": "; ".join(notes) or None,
    }]


def _clause_to_dict(clause, ctx: LeaseContext) -> dict[str, Any]:
    topic, classifier = classify(clause.text)
    base = {
        "id": f"c{clause.idx}",
        "number": _number(clause.text, clause.idx),
        "text": clause.text,
        "page": clause.page or 1,
        "confidence": "low",   # keyword baseline: never claim more
        "topic": topic,        # what the classifier thought this clause is about (shown to the tenant, who can correct it)
        "reviewed": False,
    }

    # Run every rule topic that applies and keep the most serious verdict that came from a real rule.
    best, best_topic = None, None

    # A clause with no matching topic is still checked, so rules that apply to every clause (topic "any") can run.
    for rt in rule_topics(clause.text, topic) or ["other"]:
        res = get_engine().evaluate(ClauseInput(text=clause.text, topic=rt), ctx).to_dict()
        if res["rule_id"] is None:      # no rule covered this topic
            continue
        if best is None or SEVERITY[res["verdict"]] > SEVERITY[best["verdict"]]:
            best, best_topic = res, rt

    if best is None:
        title = TITLES.get(topic, topic.title())
        return {**base, "title": title, "status": "grey",
                "explanation": f"This looks like a '{title.lower()}' clause. We do not have a checked rule for this topic yet, so it has not been assessed.",
                "reason": f"Topic guessed by {classifier}. No rule for this topic.",
                "nextSteps": [], "sources": []}

    return {**base, "title": TITLES.get(best_topic, best_topic.title()), "status": best["uiStatus"],
            "explanation": best["explanation"],
            "reason": _why(clause.text, best_topic, best, classifier),
            "nextSteps": best["next_steps"],
            "sources": _sources(best["citation"], best["basis"], best["rule_status"])}


def analyse_text(text: str, file_name: str = "lease") -> dict[str, Any]:
    """Run the whole demo pipeline on redacted lease text. Returns the frontend `Analysis` shape."""
    facts = lease_facts(text)
    ctx = LeaseContext(monthly_rent_cents=facts["monthly_rent_cents"])
    pages = text.split("\f") if "\f" in text else [text]
    parts = split_clean(pages, "demo")
    clauses = [_clause_to_dict(c, ctx) for c in parts]
    # Numbered 1, 2, 3... exactly like the saved clauses, so "Clause N" links match.
    action_list = extract_actions([{"number": str(i), "text": c.text} for i, c in enumerate(parts, start=1)])

    counts = {"red": 0, "amber": 0, "green": 0, "grey": 0}
    for c in clauses:
        counts[c["status"]] += 1

    return {
        "id": str(uuid.uuid4()),
        "fileName": file_name,
        "createdAt": datetime.now(timezone.utc).isoformat(),
        "propertyAddress": None,
        "counts": counts,
        "monthlyRentCents": facts["monthly_rent_cents"],
        "depositCents": facts["deposit_cents"],
        "tenancyStart": facts["tenancy_start"],
        "termMonths": facts["term_months"],
        "pageCount": len(pages),
        "clauses": clauses,
        "actionList": action_list,
        # extra fields the frontend can ignore; useful for the demo and the docs
        "engine": {"classifier": classifier_name(), "rulesStatus": "draft", "lawVersion": get_engine().law_version},
    }


_NUMBERING = re.compile(r"^\s*(?:clause\s+)?\d+(?:\.\d+)*[.)]?\s+", re.I)


def _window(text: str, start: int, end: int, before: int = 30, after: int = 30) -> str:
    """The clause words around [start:end], cut at word edges and marked with ... where text was left out."""
    a, b = max(0, start - before), min(len(text), end + after)
    if a > 0:
        space = text.find(" ", a, start)
        a = space + 1 if space != -1 else start
    if b < len(text):
        space = text.rfind(" ", end, b)
        b = space if space != -1 else end
    quote = text[a:b].strip()
    return ("..." if a > 0 else "") + (quote + "..." if b < len(text) else quote.rstrip(" .;,"))


def _trigger_span(text: str, topic: str) -> tuple[int, int] | None:
    """Where in the text the topic's trigger words are (used when a rule did not say which words it matched)."""
    patterns = []
    if topic == "access":
        from rules_engine.extract import NO_NOTICE
        patterns += [re.compile(p, re.I) for p in NO_NOTICE]
    if topic in TRIGGERS:
        patterns.append(TRIGGERS[topic])
    for rx in patterns:
        m = rx.search(text)
        if m:
            return m.start(), m.end()
    return None


def _quote(text: str, topic: str, matched: str | None) -> str:
    """A short quote of the clause's own words that triggered the rule: the matched words and a little around them.
    It is kept short on purpose: the lease chat sends this text to the model, and whole clauses are never sent."""
    body = " ".join(_NUMBERING.sub("", text, count=1).split())
    i = body.lower().find(" ".join(matched.split()).lower()) if matched else -1
    if i >= 0:
        return _window(body, i, i + len(matched))
    span = _trigger_span(body, topic)
    return _window(body, span[0], span[1], before=10, after=70) if span else ""


def _why(text: str, topic: str, best: dict[str, Any], classifier: str) -> str:
    """Plain-English reason shown under 'Why it was flagged'. Rules without a flag_reason keep the older wording."""
    phrase = best.get("flag_reason")
    if not phrase:
        return f"Rule {best['rule_id']} ({best['basis']}, {best['rule_status']}). Topic guessed by {classifier}." + _evidence(text, topic)
    quote = _quote(text, topic, (best.get("extracted") or {}).get("quote"))
    return f"The clause says \u201c{quote}\u201d, which {phrase}." if quote else f"This clause {phrase}."


def _evidence(text: str, topic: str) -> str:
    """Short quote of the words that triggered the rule, so the reason is specific to this clause."""
    patterns = []
    if topic == "access":
        from rules_engine.extract import NO_NOTICE
        patterns += [re.compile(p, re.I) for p in NO_NOTICE]
    if topic in TRIGGERS:
        patterns.append(TRIGGERS[topic])
    for rx in patterns:
        m = rx.search(text)
        if m:
            start, end = max(0, m.start() - 30), min(len(text), m.end() + 30)
            snippet = " ".join(text[start:end].split())
            return f' Matched: "...{snippet}...".'
    return ""