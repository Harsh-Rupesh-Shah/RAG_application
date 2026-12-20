"""Run 6: writes a note for every structure chunk, embeds note and chunk, stores chunks_contextual.

Run: uv run python -m regassist.strategies.contextual.ingest

--notes-only writes the notes and shows samples without spending any embedding quota.
Safe to re-run: notes are cached in MongoDB and stored chunks are skipped."""

import argparse
import math
import time

import httpx2
from google.genai import errors
from pymongo import UpdateOne

from regassist import gemini, store
from regassist.config import get_settings, require_settings
from regassist.evaluate import cached
from regassist.ingest import BATCH as EMBED_BATCH
from regassist.parse import DOCUMENTS
from regassist.strategies import chunks_for, collection_name
from regassist.strategies.contextual.context import BATCH, SYSTEM, Notes, add_context, contextual_text, numbered_notes


def write_notes(db, client, model: str, prompt: str, count: int, attempts: int = 3) -> list[str]:
    def make():
        for attempt in range(1, attempts + 1):
            response, _ = gemini.generate(client, model, SYSTEM, prompt, schema=Notes)
            try:
                return {"notes": numbered_notes(Notes.model_validate_json(response.text or ""), count)}
            except ValueError as error:  # also a cut-off reply; the model usually gets it right next time
                if attempt == attempts:
                    raise
                print(f"  bad reply, asking again: {str(error)[:150]}", flush=True)

    # cached: a note written again would differ, and the chunk would have to be embedded again
    return cached(db.context_notes, [model, SYSTEM, prompt], make)["notes"]


def store_chunks(collection, client, model: str, chunks: list[dict]) -> int:
    """ingest.store_document, except that the embedded text includes the note."""
    ids = [chunk["_id"] for chunk in chunks]
    stored = set(collection.distinct("_id", {"_id": {"$in": ids}}))
    new = [chunk for chunk in chunks if chunk["_id"] not in stored]
    for start in range(0, len(new), EMBED_BATCH):
        batch = new[start:start + EMBED_BATCH]
        vectors = gemini.embed(client, model, [contextual_text(c) for c in batch])
        collection.insert_many([{**c, "embedding": store.to_binary(v)} for c, v in zip(batch, vectors)])
        print(f"  embedded {start + len(batch)}/{len(new)}", flush=True)
    if stored:  # page numbers or titles can change while the embedded text does not
        collection.bulk_write([
            UpdateOne({"_id": c["_id"]}, {"$set": {key: value for key, value in c.items() if key != "_id"}})
            for c in chunks if c["_id"] in stored])
    removed = collection.delete_many({"doc_id": chunks[0]["doc_id"], "_id": {"$nin": ids}}).deleted_count
    if removed:
        print(f"  removed {removed} outdated chunks")
    return len(new)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="count the work; no API or database")
    mode.add_argument("--notes-only", action="store_true", help="write the notes and show samples; no embedding")
    args = parser.parse_args()
    settings = get_settings() if args.dry_run else require_settings()

    corpus = [(d, chunks_for(d, settings.embedding_model, "structure")) for d in DOCUMENTS]
    total = sum(len(chunks) for _, chunks in corpus)
    calls = sum(math.ceil(len(chunks) / BATCH) for _, chunks in corpus)
    print(f"{total} structure chunks: {calls} calls to {settings.gemini_model} for notes, {total} embeddings")
    if args.dry_run:
        return

    client = gemini.make_client(settings.gemini_api_key)
    db = store.get_collection(settings).database
    target = db[collection_name("contextual")]
    started = time.monotonic()
    embedded = 0
    try:
        for document, chunks in corpus:
            print(document.doc_id, flush=True)
            chunks = add_context(chunks, lambda prompt, count: write_notes(
                db, client, settings.gemini_model, prompt, count))
            if args.notes_only:
                for sample in (chunks[len(chunks) // 3], chunks[2 * len(chunks) // 3]):
                    print(f"  {sample['section']}\n    note: {sample['context']}\n"
                          f"    text: {' '.join(sample['text'].split())[:160]}...")
                continue
            embedded += store_chunks(target, client, settings.embedding_model, chunks)
    except gemini.DailyQuotaExhausted as error:
        raise SystemExit(f"Daily Gemini quota used up: {error}\nProgress is saved. "
                         "Run again after midnight Pacific time.")
    except (errors.APIError, httpx2.HTTPError, ValueError) as error:
        raise SystemExit(f"Stopped: {str(error)[:600]}\nProgress is saved; run again.")
    if args.notes_only:
        print("notes saved; run again without --notes-only to embed")
        return
    store.ensure_vector_index(target)
    print(f"done: {embedded} newly embedded, {target.count_documents({})} chunks in {target.name}, "
          f"{time.monotonic() - started:.0f}s")


if __name__ == "__main__":
    main()
