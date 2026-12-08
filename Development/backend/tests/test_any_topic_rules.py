from app.services.analysis.demo import analyse_text


def _status(text: str) -> str:
    return analyse_text(text, "lease")["clauses"][0]["status"]


def test_a_clause_with_no_topic_is_still_checked_by_rules_for_every_clause():
    # The classifier calls this a general clause, but it demands the tenant leave in 48 hours.
    assert _status("1.4 The tenant must vacate the property within 48 hours if rent is paid late.") == "red"


def test_an_ordinary_clause_with_no_topic_stays_unassessed():
    assert _status("1.1 The tenant shall keep the garden tidy.") == "grey"
