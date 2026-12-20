import pytest

from regassist.chunk import build_chunks, windows
from regassist.strategies.ingest import copy_known_vectors
from regassist.parse import DOCUMENTS, Section
from regassist.strategies import collection_name, make_chunks
from regassist.strategies.contextual import ingest as contextual_ingest
from regassist.strategies.contextual.context import BATCH, Note, Notes, add_context, numbered_notes
from regassist.strategies.cleanup import drop_footnotes, drop_headings, split_recitals
from regassist.strategies.sentence.splitter import sentence_windows, units
from regassist.strategies.structure.splitter import paragraphs, structure_windows
from regassist.strategies.parent import parents as parents_module


def lines(text: str, page: int) -> list[tuple[str, int]]:
    return [(line, page) for line in text.split("\n")]


def test_footnotes_go_and_recitals_that_look_like_them_stay():
    page1 = lines("Having regard to the opinion of the Committee (1),\n(1) The purpose of this Regulation\n"
                  "(2) This Regulation applies\n(1) OJ C 517, 22.12.2021, p. 56.\n(2) Position of the Parliament\n"
                  "of 13 March 2024.", 1)
    # page 2 has no footnotes; recital (3) continues footnote (2) and must not be taken for one
    page2 = lines("(3) AI systems can be deployed\nacross borders.", 2)
    kept = [line for line, _ in drop_footnotes(page1 + page2)]
    assert "(1) The purpose of this Regulation" in kept and "(3) AI systems can be deployed" in kept
    assert not any("OJ C" in line or "13 March" in line for line in kept)


def test_recitals_get_sections_in_sequence_only():
    preamble = Section("Preamble", lines("Whereas:\n(1) First recital\ntext (1) inline\n(3) out of sequence\n"
                                         "(2) Second recital", 1))
    sections = split_recitals([preamble, Section("Article 1: Scope", [])])
    assert [s.name for s in sections] == ["Preamble", "Recital 1", "Recital 2", "Article 1: Scope"]
    assert len(sections[1].lines) == 3  # the out-of-sequence line stays inside recital 1


def test_trailing_chapter_heading_is_removed():
    section = Section("Article 4: AI literacy", lines("Providers shall ensure literacy.\nCHAPTER II\n"
                                                      "PROHIBITED AI PRACTICES", 1))
    assert drop_headings([section])[0].lines == [("Providers shall ensure literacy.", 1)]


def words(text: str) -> list[tuple[str, int]]:
    return [(word + " ", 1) for word in text.split()]


def test_units_end_at_sentences_and_list_items_but_not_abbreviations():
    text = "1. The controller shall notify: (a) the authority; (b) the person. See OJ L 1, p. 5. Done."
    found = ["".join(w for w, _ in unit).strip() for unit in units(words(text))]
    assert found == ["1. The controller shall notify:", "(a) the authority;", "(b) the person.",
                     "See OJ L 1, p. 5.", "Done."]


def test_sentence_windows_cut_between_sentences_overlap_by_sentences_and_lose_nothing():
    sentences = [f"Sentence {n} has exactly six words." for n in range(10)]  # 6 words each
    pieces = [" ".join(w.strip() for w, _ in piece) for piece in sentence_windows(words(" ".join(sentences)), 20, 7)]
    assert all(piece.endswith(".") for piece in pieces)
    assert all(len(piece.split()) <= 20 for piece in pieces)
    assert pieces[0].split(". ")[-1].rstrip(".") == pieces[1].split(". ")[0]  # one whole sentence repeated
    assert all(any(s in piece for piece in pieces) for s in sentences)
    long_unit = words(" ".join(["word"] * 50))  # no full stop at all: falls back to word windows
    assert [len(p) for p in sentence_windows(long_unit, 20, 5)] == [len(p) for p in windows(long_unit, 20, 5)]


def test_same_text_gets_the_same_id_as_phase_1():
    sections = [Section("Article 1: Scope", [("Short article.", 3)])]
    assert make_chunks(DOCUMENTS[0], sections, "m", windows) == build_chunks(DOCUMENTS[0], sections, "m", 768)


class FakeCollection:
    def __init__(self, name, docs=()):
        self.name, self.docs = name, {d["_id"]: d for d in docs}

    def distinct(self, field, query):
        return [i for i in query["_id"]["$in"] if i in self.docs]

    def find(self, query, projection):
        return [{"_id": i, "embedding": self.docs[i]["embedding"]} for i in query["_id"]["$in"] if i in self.docs]

    def insert_many(self, docs):
        self.docs.update({d["_id"]: d for d in docs})


def test_vectors_of_identical_chunks_are_copied_not_embedded():
    baseline = FakeCollection("chunks", [{"_id": "a", "embedding": "vector-a"}])
    other = FakeCollection("evaluation_cache", [{"_id": "b", "embedding": "not a chunk collection"}])
    target = FakeCollection("chunks_sentence")
    db = type("Db", (), {"list_collection_names": lambda self: ["chunks", "evaluation_cache", "chunks_sentence"],
                         "__getitem__": lambda self, name: {"chunks": baseline, "evaluation_cache": other}[name]})()
    chunks = [{"_id": "a", "text": "same"}, {"_id": "b", "text": "new"}]
    assert copy_known_vectors(db, target, chunks) == 1
    assert target.docs["a"] == {"_id": "a", "text": "same", "embedding": "vector-a"} and "b" not in target.docs
    assert copy_known_vectors(db, target, chunks) == 0  # already stored


def line_words(*lines: str) -> list[tuple[str, int]]:
    """Words as the parser gives them: the last word of each line ends with a line break."""
    out = []
    for line in lines:
        parts = line.split()
        out += [(word + " ", 1) for word in parts[:-1]] + [(parts[-1] + "\n", 1)]
    return out


def text(piece) -> str:
    return " ".join(w.strip() for w, _ in piece)


def test_paragraphs_cut_at_numbers_in_sequence_and_keep_the_heading():
    words = line_words("Article 7 Scope", "1. First paragraph.", "5. is not next, no cut", "2. Second paragraph.",
                       "(1) counted apart from 1.", "3. Third.")
    found = [text(p) for p in paragraphs(words)]
    assert found == ["Article 7 Scope 1. First paragraph. 5. is not next, no cut", "2. Second paragraph.",
                     "(1) counted apart from 1.", "3. Third."]


def test_structure_keeps_a_short_section_whole_and_never_splits_a_paragraph_that_fits():
    words = line_words("1. Rule one applies.", "2. Unless rule two says otherwise.")
    assert [text(p) for p in structure_windows(words, 20)] == [text(words)]
    assert [text(p) for p in structure_windows(words, 6)] == ["1. Rule one applies.", "2. Unless rule two says otherwise."]


def test_a_long_paragraph_splits_at_points_each_led_by_its_opening_words():
    words = line_words("1. The following are prohibited:", "(a) first practice here;", "(b) second practice here;",
                       "(c) third practice here.")
    pieces = [text(p) for p in structure_windows(words, 13)]  # lead 5 + two points of 4
    assert pieces == ["1. The following are prohibited: (a) first practice here; (b) second practice here;",
                      "1. The following are prohibited: (c) third practice here."]


def child(cid, section, words, page=1):
    return {"_id": cid, "doc_id": "d", "document": "D", "section": section, "text": " ".join(["w"] * words),
            "page_start": page, "page_end": page}


def test_parents_are_whole_sections_or_blocks_of_neighbouring_chunks(monkeypatch):
    monkeypatch.setattr(parents_module, "PARENT_WORDS", 10)
    chunks = [child("a", "Art 1", 4, 1), child("b", "Art 1", 5, 2), child("c", "Art 2", 6), child("d", "Art 2", 6),
              child("e", "Art 2", 3)]
    parents = parents_module.build_parents(chunks)
    assert parents["a"] is parents["b"] and len(parents["a"]["text"].split()) == 9  # whole short section
    assert (parents["a"]["page_start"], parents["a"]["page_end"]) == (1, 2)
    assert parents["c"] is not parents["d"] and parents["d"] is parents["e"]  # long section: blocks of <= 10 words


def test_expand_sends_each_parent_once_best_first():
    parent = {"x": {"_id": "P1"}, "y": {"_id": "P1"}, "z": {"_id": "P2"}, "q": {"_id": "P3"}}
    hits = [{"_id": "x", "score": 0.9}, {"_id": "y", "score": 0.8}, {"_id": "z", "score": 0.7}, {"_id": "q", "score": 0.6}]
    found = parents_module.expand(hits, parent, 2)
    assert [(p["_id"], p["score"]) for p in found] == [("P1", 0.9), ("P2", 0.7)]


def test_contextual_chunks_keep_their_text_and_get_a_note_and_a_new_id():
    chunks = [{"_id": f"base{n}", "document": "A Law", "short_name": "Law", "section": f"Article {n}",
               "text": f"rule {n}", "embedding_model": "m"} for n in range(BATCH + 1)]
    calls = []

    def write(prompt, count):
        calls.append(count)
        return [f"note {len(calls)}-{n}" for n in range(count)]

    result = add_context(chunks, write)
    assert calls == [BATCH, 1]
    assert [c["text"] for c in result] == [c["text"] for c in chunks]
    assert [c["base_id"] for c in result] == [c["_id"] for c in chunks]
    assert result[-1]["context"] == "note 2-0"
    assert len({c["_id"] for c in result} | {c["_id"] for c in chunks}) == 2 * len(chunks)
    assert collection_name("contextual") == "chunks_contextual"


def test_notes_must_cover_every_passage_exactly_once():
    notes = Notes(notes=[Note(number=2, note="second"), Note(number=1, note="first")])
    assert numbered_notes(notes, 2) == ["first", "second"]
    for bad, count in ((notes, 3), (Notes(notes=[Note(number=1, note="a"), Note(number=1, note="b")]), 2),
                       (Notes(notes=[Note(number=1, note=" ")]), 1)):
        with pytest.raises(ValueError):
            numbered_notes(bad, count)


def test_a_bad_notes_reply_is_asked_again_and_only_a_good_one_is_cached(monkeypatch):
    replies = ['{"notes": []}', '{"notes": [{"number": 1, "note": "ok"}]}']
    monkeypatch.setattr(contextual_ingest.gemini, "generate",
                        lambda *args, **kwargs: (type("R", (), {"text": replies.pop(0)}), 0))
    saved = []
    cache = type("Cache", (), {"find_one": lambda self, q: None, "insert_one": lambda self, d: saved.append(d)})()
    db = type("Db", (), {"context_notes": cache})
    assert contextual_ingest.write_notes(db, None, "m", "p", 1) == ["ok"]
    assert [d["value"] for d in saved] == [{"notes": ["ok"]}]
    replies[:] = ['{"notes": []}'] * 3
    with pytest.raises(ValueError):
        contextual_ingest.write_notes(db, None, "m", "p", 1)
    assert len(saved) == 1
