"""PDF pages -> sections. A section is one article, annex or numbered heading."""

import re
from dataclasses import dataclass

from pypdf import PdfReader


@dataclass(frozen=True)
class Document:
    doc_id: str
    path: str  # relative to data/
    short_name: str  # prefixed to every chunk before embedding
    title: str  # shown in citations, includes the version
    style: str  # which heading rules apply
    numbered_sections: int  # sanity check: parsing must find exactly this many
    first_page: int = 1  # skips covers and tables of contents


DOCUMENTS = [
    Document("eu-ai-act", "raw/EU_AI_ACt.pdf", "EU AI Act",
             "EU AI Act, Regulation (EU) 2024/1689, original text of 12 July 2024 (without later amendments)",
             "eu", 113),
    Document("gdpr", "raw/GDPR_Act.pdf", "GDPR",
             "GDPR, Regulation (EU) 2016/679, Official Journal text of 4 May 2016", "eu", 99),
    Document("dpdp", "raw/DPDP_Act.pdf", "India DPDP Act 2023",
             "India Digital Personal Data Protection Act, 2023 (IndiaCode, as on 19 November 2025)",
             "india", 44, first_page=5),
    Document("nist-ai-rmf", "raw/nist/NIST.AI.100-1.pdf", "NIST AI RMF 1.0",
             "NIST AI Risk Management Framework 1.0, NIST AI 100-1 (January 2023)",
             "nist", 23, first_page=6),
    # phase 3: lookalikes of the laws above, so search can pick the wrong law
    Document("eudpr", "raw/EUDPR.pdf", "EUDPR",
             "EUDPR (data protection by EU institutions), Regulation (EU) 2018/1725, "
             "Official Journal text of 21 November 2018", "eu", 101),
    Document("led", "raw/LED.pdf", "Law Enforcement Directive",
             "Law Enforcement Directive (EU) 2016/680, Official Journal text of 4 May 2016", "eu", 65),
    Document("nis2", "raw/NIS2.pdf", "NIS2 Directive",
             "NIS2 Directive (EU) 2022/2555 on cybersecurity, Official Journal text of 27 December 2022", "eu", 46),
]

# running headers and footers, matched against a whole line
NOISE = {
    "eu": r"(EN )?OJ L, 12\.7\.2024( EN)?|(\d+/144 )?ELI: http\S+( \d+/144)?"
          r"|.*Official Journal of the European Union.*",
    "india": r"IndiaCode",
    "nist": r"NIST AI 100-1 AI RMF 1\.0|Page \d+",
}


@dataclass
class Section:
    name: str
    lines: list  # (text, page number)


def read_pages(path) -> list[str]:
    return [page.extract_text() or "" for page in PdfReader(path).pages]


def clean_lines(pages: list[str], style: str, first_page: int = 1) -> list[tuple[str, int]]:
    lines = []
    for number, text in enumerate(pages, start=1):
        if number < first_page:
            continue
        # soft hyphens split words across lines in the GDPR file
        text = re.sub("\xad\\s*", "", text).replace("\xa0", " ")
        page_lines = [line.strip() for line in text.split("\n") if line.strip()]
        if style == "india" and page_lines and page_lines[0].isdigit():
            page_lines = page_lines[1:]  # printed page number
        lines += [(line, number) for line in page_lines if not re.fullmatch(NOISE[style], line)]
    return lines


def heading_title(lines: list[tuple[str, int]], start: int) -> str:
    """The title under a heading, including wrapped continuation lines."""
    title = ""
    for text, _ in lines[start:start + 4]:
        wrapped = text[:1].islower() or re.search(r"\b(the|of|with|and|for|to|in|by)$", title)
        if title and not wrapped:
            break
        title = f"{title} {text}".strip()
    return title


def split_sections(lines: list[tuple[str, int]], style: str) -> tuple[list[Section], int]:
    """Returns the sections and how many numbered headings were found."""
    sections = [Section("Preamble", [])]
    count = 0
    in_appendix = False
    for i, (line, page) in enumerate(lines):
        following = lines[i + 1][0] if i + 1 < len(lines) else ""
        name = None
        if style == "eu":
            article = re.fullmatch(r"Article (\d+)", line)
            # only the next number in sequence: amending articles quote other laws' headings
            if article and int(article[1]) == count + 1:
                count += 1
                name = f"Article {count}: {heading_title(lines, i + 1)}"
            elif re.fullmatch(r"ANNEX [IVXL]+", line):
                name = f"Annex {line.split()[1]}: {heading_title(lines, i + 1)}"
        elif style == "india":
            heading = re.match(r"(\d+)\.\s+[A-Z]", line)
            if heading and int(heading[1]) == count + 1:
                count += 1
                title = re.split(r"\.\s*[—–]", f"{line} {following}")[0]
                name = "Section " + title
            elif line == "THE SCHEDULE":
                name = "The Schedule (penalties)"
            elif line == "STATEMENT OF OBJECTS AND REASONS":
                name = "Statement of Objects and Reasons (not part of the Act)"
        elif style == "nist":
            # numbered lists inside appendices look like headings, so stop matching there
            heading = None if in_appendix else re.match(r"(\d\.(?:\d(?:\.\d)?)?)\s+([A-Z].*)", line)
            appendix = re.fullmatch(r"Appendix ([A-D]):", line)
            if heading:
                count += 1
                name = f"Section {heading[1].rstrip('.')}: {heading[2]}"
            elif appendix:
                in_appendix = True
                name = f"Appendix {appendix[1]}: {following}"
            elif line == "Executive Summary":
                name = line
        if name:
            sections.append(Section(name, []))
        sections[-1].lines.append((line, page))
    return [s for s in sections if s.lines], count
