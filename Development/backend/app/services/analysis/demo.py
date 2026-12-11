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
from datetime import date, datetime, timedelta, timezone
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
_MONTH = (
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?"
    r"|Sept?(?:ember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?"
)
_ORD = r"(?:st|nd|rd|th)?"
# Dates as leases write them: 01/04/2026, 1.4.26, 2026-04-01, 1st April 2026, the 1st day of
# April 2026, April 1st, 2026. Numeric dates are read day first, as in Ireland.
_DATE_TOKEN = (
    r"(?:\d{4}-\d{1,2}-\d{1,2}"
    r"|\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}"
    r"|(?:the\s+)?\d{1,2}" + _ORD + r"\s+(?:day\s+)?(?:of\s+)?" + _MONTH + r",?\s+\d{4}"
    r"|" + _MONTH + r"\s+(?:the\s+)?\d{1,2}" + _ORD + r",?\s+\d{4})"
)
_GAP = r"(?:\s+(?:date|on|from|of\s+the\s+tenancy|of\s+the\s+term))*\s*(?:is|shall\s+be|will\s+be)?\s*[:\-–]?\s*"
_START_DATE = re.compile(
    r"\b(?:commenc\w*|begin\w*|start\w*)" + _GAP + r"(" + _DATE_TOKEN + r")",
    re.I,
)
# Weaker: "from 1 April 2026 to 31 March 2027", used only when no commence/start wording exists.
_FROM_DATE = re.compile(r"\b(?:from|effective)\s+(?:the\s+)?(?:date\s+of\s+)?(" + _DATE_TOKEN + r")", re.I)
_END_DATE = re.compile(
    r"\b(?:end\w*|expir\w*|terminat\w*|until|till)" + _GAP + r"(" + _DATE_TOKEN + r")",
    re.I,
)
_TO_DATE = re.compile(r"\b(?:to|and)\s+(?:and\s+including\s+)?(" + _DATE_TOKEN + r")", re.I)
_END_WINDOW = 300  # characters after the start date where "to <date>" counts as the end

_NUM_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "eighteen": 18, "twenty-four": 24, "twenty four": 24,
}
_NUM = r"(\d{1,2}|" + "|".join(sorted(_NUM_WORDS, key=len, reverse=True)) + r")"
_UNIT = r"(months?|years?)"
_TERM_EXPLICIT = re.compile(
    # "a term of twelve (12) months", "fixed term of 1 year", "period of 6 months"
    r"\b(?:term|period|duration)\s+of\s+(?:a\s+)?" + _NUM + r"(?:\s*\(\s*\d{1,2}\s*\))?\s*" + _UNIT
    # "a 12-month fixed term", "twelve month tenancy", "one year lease"
    + r"|\b" + _NUM + r"(?:\s*\(\s*\d{1,2}\s*\))?[\s-]+" + _UNIT + r"\s+(?:fixed[\s-]+term|term|tenancy|lease|letting)",
    re.I,
)


def _cents(match: re.Match | None) -> int | None:
    if not match:
        return None
    euros = int(re.sub(r"[,.]", "", match.group(1)))
    cents = int((match.group(2) or "0").ljust(2, "0"))
    return euros * 100 + cents


def _year(raw: str) -> int:
    y = int(raw)
    return y + 2000 if y < 100 else y


def _parse_date(raw: str) -> date | None:
    s = re.sub(r"\s+", " ", raw.strip())
    try:
        m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", s)
        if m:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        m = re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})", s)
        if m:
            return date(_year(m.group(3)), int(m.group(2)), int(m.group(1)))
        m = re.fullmatch(r"(?:the )?(\d{1,2})" + _ORD + r" (?:day )?(?:of )?([A-Za-z]+)\.?,? (\d{4})", s, re.I)
        if m and m.group(2).lower() in _MONTHS:
            return date(int(m.group(3)), _MONTHS[m.group(2).lower()], int(m.group(1)))
        m = re.fullmatch(r"([A-Za-z]+)\.? (?:the )?(\d{1,2})" + _ORD + r",? (\d{4})", s, re.I)
        if m and m.group(1).lower() in _MONTHS:
            return date(int(m.group(3)), _MONTHS[m.group(1).lower()], int(m.group(2)))
    except ValueError:  # 31 April and the like
        return None
    return None


def _add_months(d: date, months: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    for day in (d.day, 30, 29, 28):
        try:
            return date(year, month, day)
        except ValueError:
            continue
    raise ValueError("unreachable")


def _whole_months(start: date, end: date) -> int:
    """Whole months in a tenancy that runs from start to end inclusive: 1 Apr to 31 Mar is 12."""
    after = end + timedelta(days=1)
    months = (after.year - start.year) * 12 + (after.month - start.month)
    if _add_months(start, months) > after:
        months -= 1
    return months


def _find_dates(text: str) -> tuple[date | None, date | None]:
    """Start and end of the tenancy. The end must come after the start, or it is ignored."""
    m_start = _START_DATE.search(text) or _FROM_DATE.search(text)
    start = _parse_date(m_start.group(1)) if m_start else None
    end = None
    if m_start:
        window = text[m_start.end():m_start.end() + _END_WINDOW]
        m_end = _END_DATE.search(window) or _TO_DATE.search(window)
        end = _parse_date(m_end.group(1)) if m_end else None
    if end is None:  # the end date is often in a clause of its own
        for m_end in _END_DATE.finditer(text):
            candidate = _parse_date(m_end.group(1))
            if candidate and (start is None or candidate > start):
                end = candidate
                break
    if start and end and end <= start:
        end = None
    return start, end


def _term_months(text: str) -> int | None:
    m = _TERM_EXPLICIT.search(text)
    if not m:
        return None
    raw, unit = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
    n = int(raw) if raw.isdigit() else _NUM_WORDS[raw.lower()]
    months = n * 12 if unit.lower().startswith("year") else n
    return months if 0 < months <= 120 else None


def lease_facts(text: str) -> dict[str, Any]:
    rent_match = _RENT_BEFORE.search(text) or _RENT_AFTER.search(text)
    start, end = _find_dates(text)

    # Two dates settle the length. A stated term is only used without an end date, because leases
    # mention other periods too ("after a period of 6 months" for Part 4 rights, notice periods).
    if start and end:
        term_months = _whole_months(start, end) or None
    else:
        term_months = _term_months(text)
    # With a start and a term but no written end date, the term ends the day before the anniversary.
    if end is None and start and term_months:
        end = _add_months(start, term_months) - timedelta(days=1)

    return {
        "monthly_rent_cents": _cents(rent_match),
        "deposit_cents": _cents(_DEPOSIT.search(text)),
        "tenancy_start": start.isoformat() if start else None,
        "tenancy_end": end.isoformat() if end else None,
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
    ctx = LeaseContext(monthly_rent_cents=facts["monthly_rent_cents"],
                       tenancy_start=date.fromisoformat(facts["tenancy_start"]) if facts["tenancy_start"] else None)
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
        "tenancyEnd": facts["tenancy_end"],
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


_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9(\u201c\"])")


def _sentence(text: str, start: int, end: int, limit: int = 400) -> str:
    """The whole sentence that contains text[start:end], without its final full stop.
    A very long sentence is cut around the matching words instead, marked with ..."""
    a, b = 0, len(text)
    for m in _SENTENCE_END.finditer(text):
        if m.end() <= start:
            a = m.end()
        elif m.start() >= end:
            b = m.start()
            break
    sentence = text[a:b].strip()
    if len(sentence) > limit:
        return _window(text, start, end, before=150, after=150)
    return sentence.rstrip(" .;,")


def _quote(text: str, topic: str, matched: str | None) -> str:
    """The sentence of the clause that triggered the rule, in the clause's own words.
    The lease chat removes this quote before anything is sent to the language model."""
    body = " ".join(_NUMBERING.sub("", text, count=1).split())
    i = body.lower().find(" ".join(matched.split()).lower()) if matched else -1
    if i >= 0:
        return _sentence(body, i, i + len(matched))
    span = _trigger_span(body, topic)
    return _sentence(body, span[0], span[1]) if span else ""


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