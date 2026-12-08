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
from datetime import datetime, timezone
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
_EURO = r"€\s?([\d,]+(?:\.\d{1,2})?)"
_RENT = re.compile(r"\brent\b[^€\n]{0,60}" + _EURO + r"[^\n]{0,30}?(?:per month|monthly|a month|each month|/\s?month)", re.I)
_DEPOSIT = re.compile(r"\bdeposit\b[^€\n]{0,60}" + _EURO, re.I)


def _cents(match: re.Match | None) -> int | None:
    if not match:
        return None
    return round(float(match.group(1).replace(",", "")) * 100)


def lease_facts(text: str) -> dict[str, int | None]:
    return {"monthly_rent_cents": _cents(_RENT.search(text)), "deposit_cents": _cents(_DEPOSIT.search(text))}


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
            "reason": f"Rule {best['rule_id']} ({best['basis']}, {best['rule_status']}). Topic guessed by {classifier}." + _evidence(clause.text, best_topic),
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
        "tenancyStart": None,
        "termMonths": None,
        "pageCount": len(pages),
        "clauses": clauses,
        "actionList": action_list,
        # extra fields the frontend can ignore; useful for the demo and the docs
        "engine": {"classifier": classifier_name(), "rulesStatus": "draft", "lawVersion": get_engine().law_version},
    }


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