"""Clause splitting: each clause stops at the next clause or section, page furniture is removed,
and signature blocks / schedule tables are not attached to the clause before them."""
from language_stream.split import split_clean

HEADER = "Residential Tenancy Agreement | Apartment 4B, Willow Court"
FOOTER = "Synthetic test document. Not a real tenancy agreement. Page {n} of 4"


def page(n, body):
    return f"{HEADER}\n{body}\n\n{FOOTER.format(n=n)}"


PAGES = [
    page(1, "PART 5 DEPOSIT\n5.1 The Tenant will pay a deposit of one month's rent on signing this Agreement.\n"
            "5.2 A change to this Agreement is effective only if it is in writing and signed by the Landlord\n"
            "and the Tenant."),
    page(2, "PART 20 SPECIAL CONDITIONS\n20.7 The Landlord has told the Tenant that the apartment was last\n"
            "redecorated in 2024.\n\n\n"),
    page(3, "SIGNATURES AND ACKNOWLEDGEMENT\nSigned as an agreement by the Parties on 20 November 2026.\n\n"
            "Signed by the Landlord, Declan Fahey\nSignature:\nDate:\n\n"
            "SCHEDULE 1 INVENTORY AND CONDITION OF THE PROPERTY\n"
            "This inventory records the contents and the condition of the Property at the Start Date.\n\n"
            "Room Item Qty Condition\nLiving room Three-seater sofa 1 Good\n\nArmchair 1 Good"),
    page(4, "SCHEDULE 10 RENT ARREARS PROCEDURE\n"
            "A4 If rent remains unpaid for fourteen days, the Landlord may cut off the electricity\n"
            "and the water supply to the Property.\n"
            "A7 The Landlord may add interest on arrears at a rate of 1.5% per week."),
]


def texts():
    return [c.text for c in split_clean(PAGES, "t")]


def clause(prefix):
    return next(t for t in texts() if t.startswith(prefix))


def test_clause_stops_before_signatures_and_schedules():
    assert clause("20.7") == "20.7 The Landlord has told the Tenant that the apartment was last redecorated in 2024."


def test_headers_footers_and_headings_removed():
    joined = " ".join(texts())
    for junk in ("Page 1 of 4", "Synthetic test document", HEADER, "PART 20", "SCHEDULE 1"):
        assert junk not in joined


def test_signature_block_and_table_dropped_but_prose_kept():
    joined = " ".join(texts())
    assert "Signature:" not in joined and "Declan Fahey" not in joined
    assert "Three-seater" not in joined and "Armchair" not in joined
    assert any(t.startswith("This inventory records") for t in texts())


def test_schedule_items_are_their_own_clauses():
    assert clause("A4").endswith("the water supply to the Property.")
    assert clause("A7") == "A7 The Landlord may add interest on arrears at a rate of 1.5% per week."


def test_clause_that_mentions_signing_is_kept():
    assert clause("5.2").endswith("signed by the Landlord and the Tenant.")


def test_page_numbers_recorded():
    pages = {c.text[:4]: c.page for c in split_clean(PAGES, "t")}
    assert pages["20.7"] == 2 and pages["A4 I"] == 4


def test_single_page_text_without_form_feeds():
    text = "1. The rent is 1,800 euro per month payable in advance.\n2. The Tenant will keep the Property clean and tidy."
    assert [t[:2] for t in [c.text for c in split_clean([text], "t")]] == ["1.", "2."]


def test_part_reference_inside_sentence_is_not_a_heading():
    text = ("4.1 The procedure supplements\nPart 4 of this Agreement and applies to all arrears that the Tenant owes.")
    [only] = split_clean([text], "t")
    assert "Part 4 of this Agreement" in only.text
