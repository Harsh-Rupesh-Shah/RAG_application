"""Sections -> overlapping word windows. The baseline strategy; phase 3 compares others."""

import hashlib
import re

from regassist.parse import Document, Section

CHUNK_WORDS = 300  # roughly 400 tokens
OVERLAP_WORDS = 50


def windows(items: list, size: int = CHUNK_WORDS, overlap: int = OVERLAP_WORDS):
    start = 0
    while items:
        yield items[start:start + size]
        if start + size >= len(items):
            return
        start += size - overlap


def embedding_text(short_name: str, section: str, text: str) -> str:
    # document format that gemini-embedding-2 expects for retrieval
    return f"title: {short_name}, {section} | text: {text}"


def build_chunks(document: Document, sections: list[Section], model: str, dimensions: int) -> list[dict]:
    chunks = {}
    for section in sections:
        # each word keeps its trailing space or newline, so lists stay readable
        words = [(word, page) for line, page in section.lines for word in re.findall(r"\S+\s*", line + "\n")]
        for window in windows(words):
            text = "".join(word for word, _ in window).strip()
            to_embed = embedding_text(document.short_name, section.name, text)
            # same model, size and input -> same id -> never embedded twice
            key = hashlib.sha256(f"{model}|{dimensions}|{to_embed}".encode()).hexdigest()
            chunks[key] = {
                "_id": key,
                "doc_id": document.doc_id,
                "document": document.title,
                "short_name": document.short_name,
                "section": section.name,
                "page_start": window[0][1],
                "page_end": window[-1][1],
                "text": text,
                "embedding_model": model,
            }
    return list(chunks.values())
