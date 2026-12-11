"""The plain-English "Why it was flagged" text: every rule has a reason phrase, and the matching sentence is quoted in full."""
import yaml

from app.services.analysis.demo import _quote, analyse_text
from rules_engine.engine import RULES_FILE


def test_every_rule_has_a_short_reason_phrase():
    rules = yaml.safe_load(RULES_FILE.read_text(encoding="utf-8"))["rules"]
    for r in rules:
        phrase = r.get("flag_reason", "")
        assert phrase and phrase[0].islower() and not phrase.endswith("."), r["id"]    # it continues "...which <phrase>."


def test_a_quote_has_no_clause_number_and_no_final_full_stop():
    assert _quote("1.4 The tenant must vacate within 48 hours.", "any", "must vacate within 48 hours") == "The tenant must vacate within 48 hours"


def test_without_a_matched_phrase_the_topic_words_are_used_and_a_clause_with_neither_gets_no_quote():
    q = _quote("1.8 The tenant shall pay a deposit of EUR 4,500 equal to three months rent.", "deposit", None)
    assert "deposit of EUR 4,500" in q and not q.startswith("1.8")
    assert _quote("The tenant shall keep the garden tidy.", "other", None) == ""


def test_the_whole_sentence_with_the_matching_words_is_quoted_with_no_dots():
    text = ("1.2 Rent is due monthly. If rent is overdue, the Landlord may disconnect or suspend the electricity, gas or internet "
            "supply to the Tenant. The Tenant must then pay all costs.")
    q = _quote(text, "any", "disconnect or suspend the electricity")
    assert q == ("If rent is overdue, the Landlord may disconnect or suspend the electricity, gas or internet supply to the Tenant")


def test_a_very_long_sentence_is_cut_around_the_matching_words():
    long = ("The Tenant agrees to the following " + "and also to this " * 40 + "never to bring a complaint to the RTB " + "and to that " * 40 + ".")
    q = _quote(long, "any", "never to bring a complaint to the RTB")
    assert "never to bring a complaint to the RTB" in q and q.startswith("...") and q.endswith("...") and len(q) < 400


def test_a_clause_flagged_by_a_rule_reads_in_plain_words():
    r = analyse_text("1.6 The tenant agrees never to bring a complaint against the landlord to the RTB.")
    c = r["clauses"][0]
    assert c["status"] == "red"
    assert c["reason"] == ("The clause says \u201cThe tenant agrees never to bring a complaint against the landlord to the RTB\u201d, "
                           "which takes away your right to bring a dispute to the RTB.")


def test_a_clause_no_rule_covers_keeps_its_plain_grey_wording():
    c = analyse_text("The Tenant shall keep the property clean and tidy.")["clauses"][0]
    assert c["status"] == "grey" and "No rule for this topic" in c["reason"]
