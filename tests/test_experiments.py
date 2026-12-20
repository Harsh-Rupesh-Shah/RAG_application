import json

from regassist import experiments


def run(rows, label="", documents=None):
    config = {"label": label, "question_set": "all", "chunks": 9} | ({"documents": documents} if documents else {})
    groups = {"all": {"n": len(rows), "recall": 0.5, "complete": 0.5, "wrong_law": 0.2, "context_words": 1200.4}}
    return {"config": config, "summary": {"questions": len(rows), "groups": groups}, "rows": rows}


def test_compare_lists_fixed_broken_and_new_questions():
    old = run([{"id": "a", "complete": 0.0}, {"id": "b", "complete": 1.0}, {"id": "c", "complete": None}])
    new = run([{"id": "a", "complete": 1.0}, {"id": "b", "complete": 0.0}, {"id": "c", "complete": None},
               {"id": "d", "complete": 1.0}])
    assert experiments.changed(old["rows"], new["rows"], "complete") == (["a"], ["b"])
    text = experiments.compare(old, new)
    assert "fixed 1, broken 1" in text and "+ a" in text and "- b" in text and "not compared: d" in text
    assert "answer passed" not in text  # retrieval-only runs have no pass/fail


def test_log_has_a_row_per_run_and_marks_missing_values(tmp_path):
    (tmp_path / "1-old.json").write_text(json.dumps(run([{"id": "a"}])))
    (tmp_path / "2-new.json").write_text(json.dumps(run([{"id": "a"}], "C+D", ["gdpr", "eudpr"])))
    (tmp_path / "0-v1.json").write_text(json.dumps({"config": {}, "summary": {"retrieval": {}}, "rows": []}))
    table = experiments.log_table(sorted(tmp_path.glob("*.json")))
    assert "Not listed: 1 runs" in table and "| 0-v1" not in table
    rows = [line for line in table.splitlines() if line.startswith("| 1-") or line.startswith("| 2-")]
    assert rows[0].startswith("| 1-old | - | window | all | 1 | - | 9 | 0.50")
    assert rows[1].startswith("| 2-new | C+D | window | all | 1 | 2 | 9 |") and "| 1200 |" in rows[1]
