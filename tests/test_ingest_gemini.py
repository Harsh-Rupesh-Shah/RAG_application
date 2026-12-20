import httpx2
import pytest
from google.genai import errors

from regassist import gemini
from regassist.ingest import store_document


def api_error(code, **detail):
    return errors.APIError(code, {"error": {"code": code, "message": "limit", "details": [detail]}})


def test_retry_waits_as_told_then_succeeds(monkeypatch):
    waits = []
    monkeypatch.setattr(gemini.time, "sleep", waits.append)
    outcomes = [api_error(429, retryDelay="7s"), "ok"]

    def call():
        outcome = outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    assert gemini.with_retry(call) == "ok"
    assert waits == [8]


def test_a_timeout_is_retried_until_the_attempts_run_out(monkeypatch):
    waits = []
    monkeypatch.setattr(gemini.time, "sleep", waits.append)

    def call():
        raise httpx2.ReadTimeout("The read operation timed out")

    with pytest.raises(httpx2.ReadTimeout):
        gemini.with_retry(call, attempts=3)
    assert waits == [5, 10]


def test_daily_quota_and_bad_requests_are_not_retried(monkeypatch):
    monkeypatch.setattr(gemini.time, "sleep", lambda _: pytest.fail("must not wait"))

    def raising(error):
        def call():
            raise error
        return call

    with pytest.raises(gemini.DailyQuotaExhausted):
        gemini.with_retry(raising(api_error(429, quotaId="EmbedRequestsPerDayPerProject")))
    with pytest.raises(errors.APIError):
        gemini.with_retry(raising(api_error(400)))


class FakeCollection:
    def __init__(self):
        self.docs = {"old": {"_id": "old", "doc_id": "d"}}

    def distinct(self, field, query):
        return [i for i in query["_id"]["$in"] if i in self.docs]

    def insert_many(self, docs):
        self.docs.update({d["_id"]: d for d in docs})

    def bulk_write(self, operations):
        assert all("_id" not in op._doc["$set"] for op in operations)

    def delete_many(self, query):
        gone = [i for i in self.docs if i not in query["_id"]["$nin"]]
        for i in gone:
            del self.docs[i]
        return type("Result", (), {"deleted_count": len(gone)})


def chunks(n):
    return [{"_id": f"c{i}", "doc_id": "d", "short_name": "s", "section": "x", "text": "t"} for i in range(n)]


def test_old_chunks_survive_a_failed_run_and_go_after_a_full_one(monkeypatch):
    collection = FakeCollection()
    calls = []

    def embed(client, model, texts):
        calls.append(len(texts))
        if len(calls) == 2:
            raise gemini.DailyQuotaExhausted("stop")
        return [[0.1] * 4 for _ in texts]

    monkeypatch.setattr(gemini, "embed", embed)
    with pytest.raises(gemini.DailyQuotaExhausted):
        store_document(collection, None, "m", chunks(25))
    assert "old" in collection.docs and len(collection.docs) == 21  # first batch kept

    assert store_document(collection, None, "m", chunks(25)) == 5  # only the missing ones
    assert "old" not in collection.docs and len(collection.docs) == 25
