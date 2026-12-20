import re

import pytest

from regassist import chat, evaluate
from regassist.config import DATA_DIR
from regassist.evaluate import check_questions, evidence_ranks, retrieval_scores, summarise
from regassist.ingest import chunks_for
from regassist.parse import DOCUMENTS

QUESTIONS = evaluate.load_questions("all")


def chunk(doc, text):
    return {"doc_id": doc, "text": text}


def test_evidence_needs_the_right_document_and_ignores_line_breaks():
    evidence = [{"doc_id": "a", "quote": "within 72 hours"}, {"doc_id": "a", "quote": "absent"}]
    hits = [chunk("b", "within 72 hours"), chunk("a", "Notify WITHIN 72\nhours.")]
    assert evidence_ranks(evidence, hits) == [2, None]


def test_retrieval_scores():
    scores = retrieval_scores([None, 4, 2], [7, 4, 2])
    assert scores == {"hit": 1.0, "recall": 2 / 3, "complete": 0.0, "rr": 0.5, "deep_recall": 1.0}
    assert retrieval_scores([None], [None])["rr"] == 0.0


def test_wrong_law_counts_results_from_documents_without_evidence():
    evidence = [{"doc_id": "eudpr", "quote": "q"}, {"doc_id": "gdpr", "quote": "q"}]
    hits = [chunk(doc, "t") for doc in ("eudpr", "gdpr", "led", "nis2", "eudpr")]
    assert evaluate.wrong_law(evidence, hits) == 2 / 5


def test_question_sets_shape():
    assert len({q["id"] for q in QUESTIONS}) == len(QUESTIONS)
    assert {q["set"] for q in QUESTIONS} == {"basic", "hard", "lookalike"}
    assert [len(evaluate.load_questions(name)) for name in ("basic", "hard", "lookalike")] == [49, 43, 28]
    for q in QUESTIONS:
        assert q["question"] and q["answer"]
        assert bool(q["evidence"]) == (q["type"] != "unanswerable"), q["id"]
        # longer quotes could straddle two chunks even with the overlap
        assert all(len(e["quote"].split()) <= 45 for e in q["evidence"]), q["id"]
        for pattern in q.get("must", []):
            assert re.search(pattern, q["answer"], re.IGNORECASE), (q["id"], pattern)


@pytest.mark.skipif(not all((DATA_DIR / d.path).exists() for d in DOCUMENTS), reason="PDFs not downloaded")
def test_every_quote_is_in_the_documents():
    assert check_questions(QUESTIONS) == [] and evaluate.missing_quotes(QUESTIONS, [c for d in DOCUMENTS for c in chunks_for(d, "m")]) == []


class FakeCache:
    def __init__(self):
        self.docs = {}

    def find_one(self, query):
        return self.docs.get(query["_id"])

    def insert_one(self, doc):
        self.docs[doc["_id"]] = doc


def test_cache_runs_work_once_per_input():
    cache, calls = FakeCache(), []
    make = lambda: calls.append(1) or {"n": len(calls)}
    assert evaluate.cached(cache, ["a", "b"], make) == evaluate.cached(cache, ["a", "b"], make) == {"n": 1}
    assert evaluate.cached(cache, ["ab"], make) == {"n": 2}


def test_exact_refusal_is_graded_without_the_judge():
    assert evaluate.REFUSAL in chat.SYSTEM  # the two must stay in step
    answerable = evaluate.grade(None, None, "m", {"type": "single"}, "", evaluate.REFUSAL)
    unanswerable = evaluate.grade(None, None, "m", {"type": "unanswerable"}, "", f'"{evaluate.REFUSAL}"\n')
    assert (answerable["correctness"], unanswerable["correctness"]) == ("incorrect", "correct")
    assert not answerable["passed"] and unanswerable["passed"]
    hedged = f"{evaluate.REFUSAL} The sources only say a child is under 18 [3]."
    result = evaluate.grade(None, None, "m", {"type": "false_premise"}, "", hedged)
    assert result["refused"] and result["correctness"] == "incorrect"


def claim(difference="none", supported=True):
    return {"claim": "c", "source_text": "s", "difference": difference, "supported": supported}


@pytest.mark.parametrize("statuses, claims, expected", [
    (["same", "same"], [claim("None.")], "correct"),
    (["same", "missing"], [claim()], "partial"),
    (["same"], [claim("drops 'maximum'")], "partial"),  # judge said supported but named a difference
    (["same", "changed"], [claim()], "incorrect"),
    (["missing"], [], "incorrect"),
    ([], [], "incorrect"),
])
def test_code_decides_the_grade_from_the_judges_points(statuses, claims, expected):
    verdict = {"key_points": [{"status": s} for s in statuses], "claims": claims}
    assert evaluate.judged_correctness(verdict) == expected


def test_the_refusal_sentence_is_not_an_unsupported_claim():
    verdict = {"key_points": [{"point": "p", "answer_says": "p", "status": "same"}], "problem": "none",
               "claims": [{"claim": evaluate.REFUSAL, "source_text": "", "difference": "not in sources",
                           "supported": False}]}
    cache = type("Cache", (), {"find_one": lambda self, query: {"value": verdict}})()
    result = evaluate.grade(type("Db", (), {"llm_cache": cache}), None, "m",
                            {"type": "unanswerable", "answer": "Not in the documents."}, "p",
                            f"{evaluate.REFUSAL} The sources say nothing on this.")
    assert result["passed"] and result["unsupported"] == []


def test_citations():
    assert evaluate.citations_ok("a [1][3] b [2, 5]")
    assert not evaluate.citations_ok("no citation")
    assert not evaluate.citations_ok("a [1] b [9]")


def test_a_correct_verdict_still_fails_without_the_key_fact_or_a_citation(monkeypatch):
    verdict = {"key_points": [{"status": "same"}], "claims": [claim()], "problem": "none"}
    monkeypatch.setattr(evaluate, "judge", lambda *args: verdict)
    question = {"type": "calculation", "answer": "140", "must": ["140"]}

    def graded(answer):
        return evaluate.grade(type("Db", (), {"llm_cache": FakeCache()}), None, "m", question, "p", answer)

    assert graded("EUR 140 million [1]")["passed"]
    assert not graded("EUR 35 million [1]")["passed"]
    assert not graded("EUR 140 million")["passed"]


def test_summary_and_scorecard():
    base = {"set": "hard", "search_seconds": 0.1, "ann_overlap": 1.0}
    answer = {"answer_seconds": 2.0, "tokens_in": 10, "tokens_out": 4, "unsupported": [], "refused": False}
    rows = [base | answer | {"id": "x", "type": "scenario", "correctness": "partial", "points": 0.5, "passed": False,
                             "faithfulness": 0.5, "problem": "p", "facts_ok": False, "cited": True}
            | retrieval_scores([None], [9]),
            base | answer | {"id": "y", "type": "unanswerable", "correctness": "correct", "points": 1.0, "passed": True,
                             "faithfulness": None, "problem": "none", "facts_ok": None, "cited": None}]
    summary = summarise(rows)
    everything = summary["groups"]["all"]
    assert (everything["hit"], everything["deep_recall"], everything["points"], everything["passed"]) == (0, 1, 0.75, 0.5)
    assert summary["groups"]["unanswerable"]["hit"] is None and "set: hard" in summary["groups"]
    assert summary["answers"]["facts"] == [0, 1] and summary["answers"]["citations"] == [1, 1]
    text = evaluate.scorecard(summary, rows)
    assert "key fact missing" in text and "PASS" in text
    retrieval_only = [base | {"id": "x", "type": "scenario"} | retrieval_scores([1], [1])]
    assert "PASS" not in evaluate.scorecard(summarise(retrieval_only), retrieval_only)
