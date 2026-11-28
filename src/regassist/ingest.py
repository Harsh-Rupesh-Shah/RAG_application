"""Documents -> chunks -> embeddings -> MongoDB.  Safe to re-run: stored chunks are skipped."""

import argparse
import time

from google.genai import errors
from pymongo import UpdateOne

from regassist import gemini, store
from regassist.chunk import build_chunks, embedding_text
from regassist.config import DATA_DIR, get_settings, require_settings
from regassist.parse import DOCUMENTS, clean_lines, read_pages, split_sections

BATCH = 20


def chunks_for(document, model: str) -> list[dict]:
    path = DATA_DIR / document.path
    if not path.exists():
        raise SystemExit(f"Missing document: {path} (see docs/data-plan.md)")
    lines = clean_lines(read_pages(path), document.style, document.first_page)
    sections, count = split_sections(lines, document.style)
    # a bad parse must stop here, before it can replace good chunks in the database
    if count != document.numbered_sections:
        raise SystemExit(f"{document.doc_id}: found {count} numbered sections, "
                         f"expected {document.numbered_sections}. Check the PDF version.")
    return build_chunks(document, sections, model, gemini.DIMENSIONS)


def store_document(collection, client, model: str, chunks: list[dict]) -> int:
    """Embeds what is new, refreshes metadata, then removes this document's outdated chunks."""
    ids = [chunk["_id"] for chunk in chunks]
    stored = set(collection.distinct("_id", {"_id": {"$in": ids}}))
    new = [chunk for chunk in chunks if chunk["_id"] not in stored]
    for start in range(0, len(new), BATCH):
        batch = new[start:start + BATCH]
        texts = [embedding_text(c["short_name"], c["section"], c["text"]) for c in batch]
        vectors = gemini.embed(client, model, texts)
        # saved batch by batch, so an interrupted run keeps its progress
        collection.insert_many([{**c, "embedding": store.to_binary(v)} for c, v in zip(batch, vectors)])
        print(f"  embedded {start + len(batch)}/{len(new)}", flush=True)
    if stored:  # page numbers or titles can change while the embedded text does not
        collection.bulk_write([
            UpdateOne({"_id": c["_id"]}, {"$set": {key: value for key, value in c.items() if key != "_id"}})
            for c in chunks if c["_id"] in stored])
    # reached only when every chunk above was stored
    removed = collection.delete_many({"doc_id": chunks[0]["doc_id"], "_id": {"$nin": ids}}).deleted_count
    if removed:
        print(f"  removed {removed} outdated chunks")
    return len(new)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="parse and chunk only; no API or database")
    args = parser.parse_args()
    settings = get_settings() if args.dry_run else require_settings()

    # parse everything first, so a bad file stops the run before any quota is spent
    corpus = [(d, chunks_for(d, settings.embedding_model)) for d in DOCUMENTS]
    for document, chunks in corpus:
        words = [len(c["text"].split()) for c in chunks]
        sections = len({c["section"] for c in chunks})
        print(f"{document.doc_id:12} {sections:4} sections {len(chunks):4} chunks "
              f"avg {sum(words) / len(words):.0f} words, {sum(words)} words with overlap")
    print(f"total chunks: {sum(len(chunks) for _, chunks in corpus)}")
    if args.dry_run:
        return

    client = gemini.make_client(settings.gemini_api_key)
    collection = store.get_collection(settings)
    started = time.monotonic()
    embedded = 0
    try:
        for document, chunks in corpus:
            print(document.doc_id, flush=True)
            embedded += store_document(collection, client, settings.embedding_model, chunks)
    except gemini.DailyQuotaExhausted as error:
        raise SystemExit(f"Daily Gemini quota used up: {error}\nProgress is saved. "
                         "Run again after midnight Pacific time.")
    except errors.APIError as error:
        raise SystemExit(f"Gemini error {error.code}: {error.message}\nProgress is saved; run again.")
    store.ensure_vector_index(collection)
    print(f"done: {embedded} newly embedded, {collection.count_documents({})} chunks stored, "
          f"{time.monotonic() - started:.0f}s")


if __name__ == "__main__":
    main()
