"""MongoDB Atlas: the chunks collection and its vector index."""

import time

import certifi
from bson.binary import Binary, BinaryVectorDtype
from pymongo import MongoClient
from pymongo.operations import SearchIndexModel

from regassist.config import Settings
from regassist.gemini import DIMENSIONS

COLLECTION = "chunks"
INDEX = "vector_index"


def get_collection(settings: Settings):
    # certifi: the python.org install on macOS cannot verify the certificate without it
    client = MongoClient(settings.mongodb_uri, tlsCAFile=certifi.where(), serverSelectionTimeoutMS=10_000)
    return client[settings.mongodb_db_name][COLLECTION]


def to_binary(vector: list[float]) -> Binary:
    # 4 bytes per number instead of a BSON array of 8-byte doubles with keys
    return Binary.from_vector(vector, BinaryVectorDtype.FLOAT32)


def index_ready(collection) -> bool:
    return any(index.get("queryable") for index in collection.list_search_indexes(INDEX))


def ensure_vector_index(collection, timeout: int = 300) -> None:
    if not list(collection.list_search_indexes(INDEX)):
        definition = {"fields": [{"type": "vector", "path": "embedding",
                                  "numDimensions": DIMENSIONS, "similarity": "cosine"}]}
        collection.create_search_index(SearchIndexModel(definition=definition, name=INDEX, type="vectorSearch"))
        print(f"Created {INDEX}, waiting for it to become queryable")
    deadline = time.monotonic() + timeout
    while not index_ready(collection):
        if time.monotonic() > deadline:
            raise SystemExit(f"{INDEX} not queryable after {timeout}s; check it in the Atlas UI")
        time.sleep(5)


def vector_search(collection, vector: list[float], limit: int, exact: bool = False) -> list[dict]:
    stage = {"index": INDEX, "path": "embedding", "queryVector": to_binary(vector), "limit": limit}
    if exact:
        stage["exact"] = True  # compare against every vector
    else:
        stage["numCandidates"] = limit * 20  # HNSW candidates examined before keeping the best
    return list(collection.aggregate([
        {"$vectorSearch": stage},
        {"$set": {"score": {"$meta": "vectorSearchScore"}}},
        {"$unset": "embedding"},
    ]))
