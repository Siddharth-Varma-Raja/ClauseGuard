from language_stream.split import split_clauses


def test_an_amount_wrapped_onto_the_next_line_is_not_a_new_clause():
    text = (
        "11. Fees. On signing, the Tenant shall pay an administration fee of EUR 400 and a key fee of EUR\n"
        "150. A professional cleaning fee of EUR 300 is deducted at the end of the tenancy whether or not "
        "the Property is clean.\n\n"
        "12. Disputes. Any dispute may be referred to the Residential Tenancies Board."
    )
    clauses = split_clauses([text], "t")
    assert len(clauses) == 2
    assert "key fee of EUR 150." in clauses[0].text
    assert clauses[1].text.startswith("12. Disputes")


def test_numbered_clauses_still_split():
    text = (
        "1. The rent is EUR 2,100 per month, payable monthly in advance.\n"
        "2. The deposit is one month's rent and will be returned at the end."
    )
    assert len(split_clauses([text], "t")) == 2
