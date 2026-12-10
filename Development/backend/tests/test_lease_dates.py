"""Tenancy start, end and term as lease_facts reads them from the lease text."""

import pytest

from app.services.analysis.demo import lease_facts

GAP = "\n4. The Tenant shall keep the property clean and in good repair throughout the tenancy.\n"


@pytest.mark.parametrize(
    "text, start, end, months",
    [
        # Whole-year lease, written different ways. 1 April to 31 March is 12 months, not 11.
        ("The tenancy commences on 1st April 2026 and ends on 31st March 2027.", "2026-04-01", "2027-03-31", 12),
        ("The tenancy commences on 1st April 2026 and ends on March 31st 2027.", "2026-04-01", "2027-03-31", 12),
        ("The tenancy is from 1st April 2026 to March 31st 2027.", "2026-04-01", "2027-03-31", 12),
        ("Commencement date: the 1st day of April 2026, ending on the 31st day of March 2027.", "2026-04-01", "2027-03-31", 12),
        ("Start date: April 1, 2026. End date: March 31, 2027.", "2026-04-01", "2027-03-31", 12),
        ("Start date: 01.04.2026  End date: 31.03.2027", "2026-04-01", "2027-03-31", 12),
        ("The tenancy starts on 01/04/2026 and expires on 31/03/2027.", "2026-04-01", "2027-03-31", 12),
        # Start and end in separate clauses.
        ("2. The tenancy commences on 1 April 2026." + GAP * 3 + "7. The tenancy ends on 31 March 2027.", "2026-04-01", "2027-03-31", 12),
        # Not a whole number of months: the written end date is kept exactly.
        ("The tenancy commences on 28 Feb 2026 and ends on 31 March 2027.", "2026-02-28", "2027-03-31", 13),
        # A stated term with no end date: the term ends the day before the anniversary.
        ("This is a fixed term of twelve (12) months commencing on 1 September 2026.", "2026-09-01", "2027-08-31", 12),
        ("A 6-month tenancy starting on 15/1/2026.", "2026-01-15", "2026-07-14", 6),
        ("for a term of 1 year commencing on 01/09/2026", "2026-09-01", "2027-08-31", 12),
        # Month end: 31 August plus six months lands on the last day of February.
        ("The tenancy commences on 31 August 2026 for a term of 6 months.", "2026-08-31", "2027-02-27", 6),
    ],
)
def test_dates_and_term(text, start, end, months):
    facts = lease_facts(text)
    assert (facts["tenancy_start"], facts["tenancy_end"], facts["term_months"]) == (start, end, months)


def test_dates_beat_other_periods_in_the_lease():
    text = (
        "2. The tenancy commences on 1st April 2026 and ends on 31st March 2027." + GAP
        + "9. After a period of 6 months the Tenant acquires Part 4 rights."
    )
    facts = lease_facts(text)
    assert (facts["tenancy_end"], facts["term_months"]) == ("2027-03-31", 12)


def test_no_dates():
    facts = lease_facts("The Tenant shall pay rent monthly in advance.")
    assert facts["tenancy_start"] is None and facts["tenancy_end"] is None and facts["term_months"] is None


def test_end_before_start_is_ignored():
    facts = lease_facts("The tenancy commences on 1 April 2026. It ended on 31 March 2025.")
    assert facts["tenancy_start"] == "2026-04-01" and facts["tenancy_end"] is None


def test_impossible_date_is_ignored():
    assert lease_facts("The tenancy commences on 31 April 2026.")["tenancy_start"] is None
