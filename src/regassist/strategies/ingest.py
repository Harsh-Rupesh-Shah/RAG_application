"""Phase 3: stores one chunking strategy in its own collection, chunks_<strategy>.

Run: uv run python -m regassist.strategies.ingest --strategy sentence

Uses the phase 1 ingestion functions unchanged. Safe to re-run: stored chunks are skipped, and
a chunk that another strategy already embedded with the same text gets its vector copied."""

import argparse
import time

from google.genai import errors

from regassist import gemini, store
from regassist.config import get_settings, require_settings
from regassist.ingest import store_document
from regassist.parse import DOCUMENTS
from regassist.strategies import SPLITTERS, chunks_for, collection_name


def copy_known_vectors(db, target, chunks: list[dict]) -> int:
    """Copies vectors of identical chunks from the other strategies' collections, so they cost no quota.
    Same id means same model, size and embedded text, so the vector is exactly what Gemini would return."""
    stored = set(target.distinct("_id", {"_id": {"$in": [c["_id"] for c in chunks]}}))
    missing = {c["_id"]: c for c in chunks if c["_id"] not in stored}
    copied = 0
    for name in db.list_collection_names():
        if name == target.name or not (name == "chunks" or name.startswith("chunks_")) or not missing:
            continue
        found = list(db[name].find({"_id": {"$in": list(missing)}}, {"embedding": 1}))
        if found:
            target.insert_many([{**missing.pop(doc["_id"]), "embedding": doc["embedding"]} for doc in found])
            copied += len(found)
    return copied


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strategy", required=True, choices=list(SPLITTERS),
                        help="the baseline and contextual have their own ingest; parent needs none")
    parser.add_argument("--dry-run", action="store_true", help="parse and chunk only; no API or database")
    args = parser.parse_args()
    settings = get_settings() if args.dry_run else require_settings()
    model = settings.embedding_model

    # parse everything first, so a bad file stops the run before any quota is spent
    corpus = [(d, chunks_for(d, model, args.strategy)) for d in DOCUMENTS]
    for document, chunks in corpus:
        words = [len(c["text"].split()) for c in chunks]
        sections = len({c["section"] for c in chunks})
        print(f"{document.doc_id:12} {sections:4} sections {len(chunks):4} chunks "
              f"avg {sum(words) / len(words):.0f} words, {sum(words)} words with overlap")
    print(f"total chunks: {sum(len(chunks) for _, chunks in corpus)}")
    if args.dry_run:
        ids = {c["_id"] for _, chunks in corpus for c in chunks}
        known = set()
        for other in ["window", *SPLITTERS]:  # vectors are copied from every strategy already stored
            if other != args.strategy:
                other_ids = {c["_id"] for d in DOCUMENTS for c in chunks_for(d, model, other)}
                print(f"identical to a {other} chunk: {len(ids & other_ids)}")
                known |= other_ids
        print(f"to embed if those strategies are stored: {len(ids - known)}")
        return

    client = gemini.make_client(settings.gemini_api_key)
    db = store.get_collection(settings).database
    target = db[collection_name(args.strategy)]
    started = time.monotonic()
    embedded = copied = 0
    try:
        for document, chunks in corpus:
            print(document.doc_id, flush=True)
            copied += copy_known_vectors(db, target, chunks)
            embedded += store_document(target, client, model, chunks)
    except gemini.DailyQuotaExhausted as error:
        raise SystemExit(f"Daily Gemini quota used up: {error}\nProgress is saved. "
                         "Run again after midnight Pacific time.")
    except errors.APIError as error:
        raise SystemExit(f"Gemini error {error.code}: {error.message}\nProgress is saved; run again.")
    store.ensure_vector_index(target)
    print(f"done: {embedded} newly embedded, {copied} vectors copied, {target.count_documents({})} chunks "
          f"in {target.name}, {time.monotonic() - started:.0f}s")


if __name__ == "__main__":
    main()
