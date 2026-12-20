"""Sentences and list items, packed into chunks of at most 300 words."""

import re

from regassist.chunk import CHUNK_WORDS, OVERLAP_WORDS, windows

# words ending in a full stop that do not end a sentence
ABBREVIATIONS = {"p.", "pp.", "no.", "art.", "e.g.", "i.e.", "cf.", "para."}
# what can open a new sentence or list item: (a), (12), 1., a capital, an opening quote, a bullet
UNIT_START = re.compile(r"\(\w{1,4}\)|\d+\.|[A-Z‘“\"•]")


def units(words: list) -> list[list]:
    """Splits (word, page) pairs into sentences and list items: a cut after . ; or : when the next word opens one."""
    found, start = [], 0
    for i in range(len(words) - 1):
        word, following = words[i][0].strip(), words[i + 1][0].strip()
        ends = (word[-1] in ".;:" and word.lower() not in ABBREVIATIONS
                and not (i == start and re.fullmatch(r"\d+\.", word)))  # "1." opening a unit numbers a paragraph
        if ends and UNIT_START.match(following):
            found.append(words[start:i + 1])
            start = i + 1
    return found + [words[start:]] if words[start:] else found


def sentence_windows(words: list, size: int = CHUNK_WORDS, overlap: int = OVERLAP_WORDS):
    """Like windows, but cuts only between sentences or list items, and overlaps by whole sentences."""
    current, fresh = [], False  # fresh: current holds text that no earlier chunk had

    def length(group):
        return sum(len(unit) for unit in group)

    for unit in units(words):
        if fresh and length(current) + len(unit) > size:
            yield [word for u in current for word in u]
            tail = []
            for u in reversed(current):  # the last whole sentences that fit in the overlap
                if length(tail) + len(u) > overlap:
                    break
                tail.insert(0, u)
            current, fresh = tail, False
        if length(current) + len(unit) > size:
            current = []  # the overlap would push this chunk over the size
        if len(unit) > size:  # a list or table without full stops: cut it by words
            yield from windows(unit, size, overlap)
            continue
        current.append(unit)
        fresh = True
    if fresh:
        yield [word for u in current for word in u]
