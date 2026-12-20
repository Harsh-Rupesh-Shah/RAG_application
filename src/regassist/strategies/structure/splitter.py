"""Sections cut at paragraphs, then points, then sentences."""

import re

from regassist.chunk import CHUNK_WORDS, OVERLAP_WORDS
from regassist.strategies.sentence.splitter import sentence_windows

# a numbered paragraph at the start of a line: "2." (EU) or "(2)" (Indian sub-section, EU definition)
PARAGRAPH = re.compile(r"(\d+)\.|\((\d+)\)")
# a point at the start of a line: (a), (b), (iv)
POINT = re.compile(r"\([a-z]{1,4}\)")
LEAD_WORDS = 60  # a paragraph's opening words are repeated before its points only if this short


def line_start(words: list, i: int) -> bool:
    return i == 0 or words[i - 1][0].endswith("\n")


def split_at(words: list, cuts: list[int]) -> list[list]:
    edges = [0, *cuts, len(words)]
    return [words[a:b] for a, b in zip(edges, edges[1:]) if words[a:b]]


def paragraphs(words: list) -> list[list]:
    """Cuts before each numbered paragraph. Numbers must run in sequence, so a "5." that is not
    the next paragraph does not cut; "1." and "(1)" are counted separately."""
    last, cuts = {"dot": 0, "paren": 0}, []
    for i, (word, _) in enumerate(words):
        number = line_start(words, i) and PARAGRAPH.fullmatch(word.strip())
        if number:
            kind = "dot" if number[1] else "paren"
            value = int(number[1] or number[2])
            if last[kind] == 0 or value == last[kind] + 1:  # the first may be any number: "(1)" can be mid-line
                cuts.append(i)
                last[kind] = value
    return split_at(words, cuts[1:])  # text before the first paragraph (the heading) stays with it


def points(paragraph: list) -> tuple[list, list[list]]:
    """The paragraph's opening words, and its points."""
    cuts = [i for i in range(1, len(paragraph)) if line_start(paragraph, i) and POINT.fullmatch(paragraph[i][0].strip())]
    if not cuts:
        return paragraph, []
    parts = split_at(paragraph, cuts)
    return parts[0], parts[1:]


def pack(pieces: list[list], size: int, lead: list = ()):
    """Joins whole pieces into chunks of at most size words, each starting with lead."""
    chunk = []
    for piece in pieces:
        if chunk and len(lead) + len(chunk) + len(piece) > size:
            yield [*lead, *chunk]
            chunk = []
        chunk += piece
    if chunk:
        yield [*lead, *chunk]


def split_long(paragraph: list, size: int):
    """A paragraph over the size: by its points, each chunk led by the paragraph's opening words."""
    intro, items = points(paragraph)
    if not items:
        yield from sentence_windows(paragraph, size, min(OVERLAP_WORDS, size // 2))
        return
    lead = intro if len(intro) <= LEAD_WORDS else []
    pieces = items if lead else [intro, *items]
    room = size - len(lead)
    fitting = []
    for piece in pieces:
        if len(piece) <= room:
            fitting.append(piece)
            continue
        yield from pack(fitting, size, lead)  # keep the order: what fits so far, then this piece
        fitting = []
        # an overlap as big as the room would make the word windows step backwards forever
        yield from ([*lead, *part] for part in sentence_windows(piece, room, min(OVERLAP_WORDS, room // 2)))
    yield from pack(fitting, size, lead)


def structure_windows(words: list, size: int = CHUNK_WORDS):
    short = []  # paragraphs that fit, waiting to be packed together
    for paragraph in paragraphs(words):
        if len(paragraph) <= size:
            short.append(paragraph)
            continue
        yield from pack(short, size)
        short = []
        yield from split_long(paragraph, size)
    yield from pack(short, size)
