"""Split lease text into clauses.

Pages arrive as a list of strings (the extractor joins them with a form feed). The text is cut into
chunks at three kinds of line:

    clause start    "4.2 The Tenant ...", "(a) ...", "A4 ..." (schedule items), bullets
    section heading "PART 20 SPECIAL CONDITIONS", "SCHEDULE 1 INVENTORY ...", "SIGNATURES AND ...",
                    or any other short all-capitals line
    signature block "Signed by the Landlord ...", "Signature: ...", after a blank line

Each clause chunk runs until the next of those lines, so a clause no longer swallows the signatures,
schedules or headings after it. Signature blocks are dropped. Text under a heading that is not a
numbered clause is kept only where it reads as prose (an inventory or meter table is dropped, but a
schedule's numbered items are still split into clauses). Running page headers and footers (a line
repeated at the top or bottom of most pages, "Page 3 of 32") are removed before splitting.
"""
import re
from collections import Counter

from .schema import Clause

# "4.", "4.2", "4.2.1", "1)", "(a)", "(iv)", "(12)", "A4" / "F20" (capital letters only), bullets.
START = re.compile(
    r"^\s*(?:clause\s+)?(?:\d+(?:\.\d+)+\.?|\d+[.)]|(?-i:[A-Z]{1,2}\d{1,2}(?:\.\d+)*\.?)"
    r"|\((?:[a-z]|[ivxl]{2,6}|\d{1,2})\)|[•*-])\s+\S",
    re.I,
)

# Section headings in capitals: "PART 20 ...", "SCHEDULE 1 ...", "FIRST SCHEDULE", "SIGNED", ...
HEADING = re.compile(
    r"^\s*(?:PART|SCHEDULE|APPENDIX|ANNEX|ANNEXURE|SECTION|ARTICLE)\s+(?:\d+|[IVXL]+|[A-Z])\b"
    r"|^\s*(?:(?:FIRST|SECOND|THIRD|FOURTH|FIFTH|SIXTH) SCHEDULE|SPECIAL CONDITIONS|SIGNED|SIGNATURES?"
    r"|IN WITNESS WHEREOF|EXECUTION)\b"
)
# The same in title case ("Schedule 1 Inventory"), trusted only at the start of a paragraph and when
# the next word is capitalised, so "Part 4 of this Agreement" inside a sentence is not a heading.
TITLE_HEADING = re.compile(
    r"^\s*(?:Part|Schedule|Appendix|Annex|Annexure|Section|Article)\s+(?:\d+|[IVXL]+|[A-Z])\b(?:\s+[A-Z(]|\s*$)"
)
# A signature block starts a paragraph with one of these.
SIGNATURE_START = re.compile(
    r"^\s*(?:signed\s+(?:by|for|as|on behalf)\b|signature\s*:|in witness whereof|witness(?:ed)?\s+(?:to|by)\b"
    r"|executed\s+as\b)",
    re.I,
)
# Headings whose whole section is signatures or receipts, not lease terms.
SIGNATURE_SECTION = re.compile(r"sign|witness|execut|acknowledg", re.I)

PAGE_NUMBER = re.compile(r"^\s*(?:page\s+\d+(?:\s+of\s+\d+)?|-?\s*\d{1,3}\s*-?|\d+\s*\|\s*p\s?age)\s*$", re.I)
FOOTER = re.compile(r"\s*\d+\s*\|\s*P\s?age\b|\s*Page\s*\|\s*\d+\s*of\s*\d+|\bPage\s+\d+\s+of\s+\d+\b", re.I)

EDGE_LINES = 2      # lines checked at the top and at the bottom of each page for running headers/footers
LONG_LINE = 45      # a line at least this long is part of a sentence, not a table cell


def clean_text(text):
    """Remove page footers like '1 | P age' or 'Page 3 of 32' and tidy the spaces."""
    return " ".join(FOOTER.sub(" ", text).split())


def _norm(line):
    return re.sub(r"\d+", "#", " ".join(line.split()).lower())


def _strip_page_furniture(pages):
    """Each page as a list of lines, with running headers/footers and page numbers blanked out."""
    split = [page.splitlines() for page in pages]
    edges = []
    for lines in split:
        filled = [i for i, line in enumerate(lines) if line.strip()]
        edges.append(set(filled[:EDGE_LINES] + filled[-EDGE_LINES:]))
    repeated = set()
    if len(pages) >= 3:
        counts = Counter()
        for lines, edge in zip(split, edges):
            counts.update({_norm(lines[i]) for i in edge})
        repeated = {line for line, n in counts.items() if n >= max(3, len(pages) // 2)}
    out = []
    for lines, edge in zip(split, edges):
        out.append(["" if (i in edge and _norm(line) in repeated) or PAGE_NUMBER.match(line) else line
                    for i, line in enumerate(lines)])
    return out


def _is_caps_heading(line):
    letters = [c for c in line if c.isalpha()]
    return len(letters) >= 4 and line.upper() == line and len(line) <= 90 and not line.endswith(".")


def _line_kind(line, paragraph_start):
    if START.match(line):
        return "clause"
    if HEADING.match(line) or _is_caps_heading(line) or (paragraph_start and TITLE_HEADING.match(line)):
        return "heading"
    if paragraph_start and SIGNATURE_START.match(line):
        return "signature"
    return None


# An amount wrapped onto the next line ("a key fee of EUR" / "150. A cleaning fee ...") starts with a
# number and a full stop, but it is the rest of the sentence, not a new clause.
ENDS_WITH_CURRENCY = re.compile(r"(?:EUR|\u20ac|[$\u00a3])\s*$", re.I)


def _wrapped_amount(current, paragraph_start):
    if paragraph_start or not current or not current["lines"]:
        return False
    return bool(ENDS_WITH_CURRENCY.search(current["lines"][-1]))


def _chunks(pages):
    """Cut the pages into chunks: {"kind", "heading", "lines", "page"}. "" in lines = a blank line."""
    chunks, current = [], None
    for page_no, lines in enumerate(_strip_page_furniture(pages), 1):
        paragraph_start = True
        for raw in lines:
            line = raw.strip()
            if not line:
                if current:
                    current["lines"].append("")
                paragraph_start = True
                continue
            kind = _line_kind(line, paragraph_start)
            if kind == "clause" and _wrapped_amount(current, paragraph_start):
                kind = None
            if kind:
                current = {"kind": kind, "heading": "" if kind == "clause" else line,
                           "lines": [line] if kind == "clause" else [], "page": page_no}
                chunks.append(current)
            else:
                if current is None:
                    current = {"kind": "heading", "heading": "", "lines": [], "page": page_no}
                    chunks.append(current)
                current["lines"].append(line)
            paragraph_start = False
    return chunks


def _paragraphs(lines):
    paragraph = []
    for line in lines + [""]:
        if line:
            paragraph.append(line)
        elif paragraph:
            yield paragraph
            paragraph = []


def _prose(lines):
    """The paragraphs that read as sentences; table rows (short lines, no full stop) are left out.

    A paragraph is kept when it ends like a sentence and is one line, or mostly long lines. A table
    is many short lines, and its rows don't end with a full stop.
    """
    kept = []
    for paragraph in _paragraphs(lines):
        long_lines = sum(len(line) >= LONG_LINE for line in paragraph)
        sentence = paragraph[-1].rstrip().endswith((".", ";", ")"))
        if sentence and (len(paragraph) == 1 or long_lines * 2 >= len(paragraph)):
            kept += paragraph
    return kept


def split_clauses(pages, lease_id):
    clauses = []
    for chunk in _chunks(pages):
        if chunk["kind"] == "signature" or SIGNATURE_SECTION.search(chunk["heading"]):
            continue
        lines = chunk["lines"] if chunk["kind"] == "clause" else _prose(chunk["lines"])
        text = " ".join(" ".join(lines).split())
        if len(text) > 20:
            clauses.append(Clause(lease_id=lease_id, idx=len(clauses), text=text, page=chunk["page"]))
    return clauses


# Only a block that IS a signature line, not a clause that mentions signing ("must be signed by both").
SIGNATURE = re.compile(r"^(?:signed\s+(?:by|for|as)\b|signature\b|in witness whereof|witness(?:ed)?\b)", re.I)


def is_junk(text):
    t = text.strip()
    if len(t) < 40:                       # a heading or a fragment
        return True
    if t.isupper() and len(t) < 100:      # an all-caps heading such as "DEPOSIT"
        return True
    if len(t) < 300 and SIGNATURE.search(t):   # a signature or witness block
        return True
    return False


def split_clean(pages, lease_id):
    """Split into clauses, then strip page footers and drop junk clauses."""
    out = []
    for c in split_clauses(pages, lease_id):
        text = clean_text(c.text)
        if not is_junk(text):
            out.append(c.model_copy(update={"text": text, "idx": len(out)}))
    return out
