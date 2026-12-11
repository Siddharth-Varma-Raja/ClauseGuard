"""Clauses from the ClauseGuard test lease that must be flagged, and the clean ones that must not."""
import pytest

from app.services.analysis.demo import analyse_text

FLAGGED = [
    ("If any rent is more than 14 days overdue, the Landlord may disconnect or suspend the electricity, gas or internet supply to the Property until the arrears are paid in full.", "red", "cut off electricity"),
    ("If rent is more than 28 days overdue, the Landlord may change the locks to the Property and may hold the Tenant's belongings until all arrears are paid.", "red", "lock you out"),
    ("The Tenant confirms that the rent will not be paid with the help of Housing Assistance Payment (HAP) or Rent Supplement.", "red", "discrimination"),
    ("The Tenant shall keep the interior of the Property, including the boiler, heating system, plumbing and appliances, in good repair and shall pay for any repairs to them needed during the tenancy, other than structural repairs.", "red", "pay for repairs"),
    ("The rent will increase by 2% on each anniversary of the start date. Because this increase is within the national 2% cap, no separate rent review notice is needed.", "red", "rent rise more often"),
    ("Sale. After the first six months, the Landlord may end the tenancy during the 6-year Tenancy of Minimum Duration if the Landlord decides to sell the Property, by serving a valid Notice of Termination giving the notice period in clause 41.", "red", "to sell during the 6-year term"),
    ("The Landlord will send a copy of any Notice of Termination served by the Landlord to the RTB within 28 days of serving it on the Tenant.", "red", "tell the RTB"),
    ("At the end of the tenancy, the Tenant will pay for a professional clean. The cost of EUR 250 will be deducted from the deposit, whatever the condition in which the Property is left.", "amber", "fixed fee"),
]
FINE = [
    "The Tenant will not assign or sub-let the tenancy without the Landlord's prior written consent, which the Landlord may refuse at the Landlord's absolute discretion.",
    "Where more than one person is the Tenant, each of them is jointly and severally liable for all of the Tenant's obligations under this Agreement.",
    "The Tenant must continue to pay the full rent while any dispute, including a complaint about repairs, is before the RTB, unless the Landlord and the Tenant agree otherwise.",
    "First six months. During the first six months of the tenancy, the Landlord may end the tenancy for any reason, or for no stated reason, by serving a valid Notice of Termination giving 90 days' notice.",
    "At the end of a 6-year Tenancy of Minimum Duration, the Landlord may end the tenancy to sell, for own or family occupation, for substantial refurbishment, or for a change of use.",
    "The Tenant will not alter or improve the Property, or change the locks, without the Landlord's written consent.",
    "If the Tenant receives Housing Assistance Payment (HAP), the HAP portion is paid directly to the Landlord by the local authority.",
    "The Landlord will not disconnect services, change the locks or make unscheduled visits without good reason.",
    "The Landlord is not responsible for repairing damage caused by the Tenant, other occupants or visitors beyond normal wear and tear.",
]


@pytest.mark.parametrize("text,status,words", FLAGGED)
def test_problem_clause_is_flagged(text, status, words):
    c = analyse_text(text)["clauses"][0]
    assert c["status"] == status and words in c["reason"], c["reason"]
    assert c["reason"].count("\u201d, which ") == 1                 # reads as one sentence


@pytest.mark.parametrize("text", FINE)
def test_fair_clause_is_not_flagged(text):
    assert analyse_text(text)["clauses"][0]["status"] not in ("red", "amber")


def test_a_date_bound_rule_never_shows_an_unfilled_template():
    from rules_engine import ClauseInput, Engine, LeaseContext
    r = Engine(include_drafts=True).evaluate(ClauseInput(text="The landlord must give 28 days notice to end the tenancy.", topic="termination"), LeaseContext())
    assert "{" not in r.explanation and "}" not in r.explanation, r.explanation


def test_the_tenancy_start_in_the_lease_reaches_the_rules():
    r = analyse_text("Start date: 01/04/2026. The Landlord must give 28 days notice to end the tenancy.")
    assert r["tenancyStart"] == "2026-04-01"
    assert all("{reason}" not in c["explanation"] for c in r["clauses"])
