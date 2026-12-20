"""Phase 3 chunking strategies, one folder per method. Phase 1 code is reused, never changed.

window      the phase 1 baseline: 300-word windows, 50 words overlap (regassist/chunk.py)
sentence    run 2: cleanup.py, then cuts only between sentences or list items (sentence/)
structure   run 3: cleanup.py, then cuts at the law's paragraphs and points (structure/)
parent      run 5: searches the structure chunks, sends their whole sections (parent/)
contextual  run 6: structure chunks, each embedded with a model-written note (contextual/)

cleanup.py  parsing clean-up shared by every strategy except the baseline
ingest.py   stores one strategy in its own collection: python -m regassist.strategies.ingest
"""

import hashlib
import re

from regassist import gemini, ingest
from regassist.chunk import embedding_text
from regassist.parse import Document, Section
from regassist.strategies.cleanup import clean_sections
from regassist.strategies.sentence.splitter import sentence_windows
from regassist.strategies.structure.splitter import structure_windows

SPLITTERS = {"sentence": sentence_windows, "structure": structure_windows}  # a new method adds its folder and one entry here
# strategies that search another strategy's stored chunks and only change what the answer model gets
REUSES = {"parent": "structure"}
# strategies with another strategy's chunk texts, but their own vectors and collection
SAME_TEXT = {"contextual": "structure"}
STRATEGIES = ["window", *SPLITTERS, *REUSES, *SAME_TEXT]


def make_chunks(document: Document, sections: list[Section], model: str, splitter) -> list[dict]:
    """chunk.build_chunks with a different splitter. Same fields and the same id rule, so a chunk
    cut identically by two strategies has one id and is embedded once."""
    chunks = {}
    for section in sections:
        words = [(word, page) for line, page in section.lines for word in re.findall(r"\S+\s*", line + "\n")]
        for piece in splitter(words):
            text = "".join(word for word, _ in piece).strip()
            to_embed = embedding_text(document.short_name, section.name, text)
            key = hashlib.sha256(f"{model}|{gemini.DIMENSIONS}|{to_embed}".encode()).hexdigest()
            chunks[key] = {"_id": key, "doc_id": document.doc_id, "document": document.title,
                           "short_name": document.short_name, "section": section.name,
                           "page_start": piece[0][1], "page_end": piece[-1][1], "text": text,
                           "embedding_model": model}
    return list(chunks.values())


def chunks_for(document: Document, model: str, strategy: str) -> list[dict]:
    strategy = REUSES.get(strategy, SAME_TEXT.get(strategy, strategy))
    if strategy == "window":
        return ingest.chunks_for(document, model)  # the phase 1 baseline, exactly as before
    return make_chunks(document, clean_sections(document), model, SPLITTERS[strategy])


def collection_name(strategy: str) -> str:
    # one collection per strategy, so the baseline collection, its index and chat stay untouched
    strategy = REUSES.get(strategy, strategy)
    return "chunks" if strategy == "window" else f"chunks_{strategy}"
