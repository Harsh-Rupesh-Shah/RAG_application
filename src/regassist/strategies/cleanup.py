"""Parsing clean-up (method D), shared by every phase 3 strategy except the baseline.

Phase 1 parsing left footnotes in the text, put all recitals in one "Preamble" section and
left chapter headings at the end of the article before them. This fixes all three."""

import re

from regassist.config import DATA_DIR
from regassist.parse import Document, Section, clean_lines, read_pages, split_sections

# recitals in each EU text, to check the clean-up the way numbered_sections checks articles
RECITALS = {"eu-ai-act": 180, "gdpr": 173, "eudpr": 89, "led": 107, "nis2": 144}
HEADING = re.compile(r"(CHAPTER|SECTION|Section|TITLE) [IVXL\d]+")


def drop_footnotes(lines: list[tuple[str, int]]) -> list[tuple[str, int]]:
    """Removes the footnote block at the bottom of Official Journal pages: (1) OJ C 517, ...

    Recitals look the same, so a block counts as footnotes only if its numbers run on without
    a gap to the page end, start at 1 or continue the last footnote, and the first number
    appears earlier on the page as a marker, as in "Committee (1)"."""
    kept, last = [], 0
    for page in dict.fromkeys(page for _, page in lines):
        page_lines = [line for line, number in lines if number == page]
        numbered = [(i, int(m[1])) for i, line in enumerate(page_lines) if (m := re.match(r"\((\d+)\) +[A-Z]", line))]
        start = len(page_lines)
        for k, (i, first) in enumerate(numbered):
            numbers = [n for _, n in numbered[k:]]
            if (first in (1, last + 1) and numbers == list(range(first, first + len(numbers)))
                    and re.search(rf"\S \({first}\)", " ".join(page_lines[:i]))):
                start, last = i, numbers[-1]
                break
        kept += [(line, page) for line in page_lines[:start]]
    return kept


def split_recitals(sections: list[Section]) -> list[Section]:
    """Gives each recital, (1) to (n) in sequence before Article 1, its own section."""
    parts = [Section("Preamble", [])]
    for line, page in sections[0].lines:
        number = re.match(r"\((\d+)\) +\S", line)
        if number and int(number[1]) == len(parts):  # Preamble plus n-1 recitals so far: the next is n
            parts.append(Section(f"Recital {number[1]}", []))
        parts[-1].lines.append((line, page))
    return [part for part in parts if part.lines] + sections[1:]


def drop_headings(sections: list[Section]) -> list[Section]:
    """Chapter and section headings fall at the end of the article before them; remove them."""
    for section in sections:
        tail = len(section.lines) - 6
        cut = next((i for i, (line, _) in enumerate(section.lines) if i >= tail and HEADING.fullmatch(line)), None)
        if cut:  # 0 would be a heading that opens a section, which is not a stray one
            del section.lines[cut:]
    return sections


def clean_sections(document: Document) -> list[Section]:
    """Phase 1 parsing plus the clean-up above, with the same safety checks."""
    path = DATA_DIR / document.path
    if not path.exists():
        raise SystemExit(f"Missing document: {path} (see docs/data-plan.md)")
    lines = clean_lines(read_pages(path), document.style, document.first_page)
    if document.style == "eu":
        lines = drop_footnotes(lines)
    sections, count = split_sections(lines, document.style)
    if count != document.numbered_sections:
        raise SystemExit(f"{document.doc_id}: found {count} numbered sections, expected {document.numbered_sections}")
    if document.style == "eu":
        sections = split_recitals(sections)
        found = sum(s.name.startswith("Recital ") for s in sections)
        if found != RECITALS[document.doc_id]:
            raise SystemExit(f"{document.doc_id}: found {found} recitals, expected {RECITALS[document.doc_id]}")
    return drop_headings(sections)
