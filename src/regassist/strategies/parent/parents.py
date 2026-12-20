"""Child chunk -> parent text, and search hits -> parents."""

from itertools import groupby

PARENT_WORDS = 800  # 97% of sections fit whole


def build_parents(chunks: list[dict]) -> dict[str, dict]:
    """Child id -> parent: the child's section, or for long sections the block of up to
    PARENT_WORDS words of consecutive chunks that holds it. Chunks must be in document order."""
    parents = {}
    for (doc_id, section), group in groupby(chunks, key=lambda c: (c["doc_id"], c["section"])):
        blocks = [[]]
        for child in group:
            size = sum(len(c["text"].split()) for c in blocks[-1])
            if blocks[-1] and size + len(child["text"].split()) > PARENT_WORDS:
                blocks.append([])
            blocks[-1].append(child)
        for number, block in enumerate(blocks):
            parent = {**block[0], "_id": f"{doc_id}|{section}|{number}", "page_end": block[-1]["page_end"],
                      "text": "\n".join(c["text"] for c in block)}
            parents.update({child["_id"]: parent for child in block})
    return parents


def expand(hits: list[dict], parents: dict[str, dict], k: int) -> list[dict]:
    """The parents of the hits, best first, each once, at most k. A parent keeps its best child's score."""
    found = {}
    for hit in hits:
        parent = parents[hit["_id"]]
        found.setdefault(parent["_id"], {**parent, "score": hit["score"]})
        if len(found) == k:
            break
    return list(found.values())
