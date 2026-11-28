from regassist.chunk import build_chunks, windows
from regassist.parse import DOCUMENTS, clean_lines, split_sections


def test_eu_headings_follow_sequence_and_noise_is_dropped():
    pages = ["Whereas:\nArticle 1\nSubject matter\n1. This Regulation\nEN OJ L, 12.7.2024",
             "Article 2\nScope of the\nRegulation\n‘Article 58\nquoted from another law\ninter\xad\nnational"]
    sections, count = split_sections(clean_lines(pages, "eu"), "eu")
    assert count == 2
    assert [s.name for s in sections] == ["Preamble", "Article 1: Subject matter",
                                          "Article 2: Scope of the Regulation"]
    text = [line for line, _ in sections[-1].lines]
    assert "international" in text and "quoted from another law" in text
    assert not any("OJ L" in line for s in sections for line, _ in s.lines)


def test_india_sections_ignore_contents_pages_and_footnotes():
    pages = ["1\nARRANGEMENT\n1. Short title.\nIndiaCode",
             "2\n1. Short title.—(1) This Act\n*1. 13th November\n2. Definitions.–– In this Act\nTHE SCHEDULE\n1. Breach"]
    sections, count = split_sections(clean_lines(pages, "india", first_page=2), "india")
    assert count == 2
    assert [s.name for s in sections] == ["Section 1. Short title", "Section 2. Definitions",
                                          "The Schedule (penalties)"]


def test_windows_overlap_cover_everything_and_leave_no_redundant_tail():
    parts = list(windows(list(range(25)), size=10, overlap=3))
    assert parts[0][-3:] == parts[1][:3]
    assert sorted({x for part in parts for x in part}) == list(range(25))
    assert len(parts[-1]) > 3
    assert list(windows(list(range(10)), size=10, overlap=3)) == [list(range(10))]


def test_chunk_ids_are_stable_and_change_with_the_model():
    sections, _ = split_sections([("Article 1", 4), ("Title", 4), ("body text", 5)], "eu")
    first = build_chunks(DOCUMENTS[0], sections, "model-a", 768)
    assert first == build_chunks(DOCUMENTS[0], sections, "model-a", 768)
    assert first[0]["_id"] != build_chunks(DOCUMENTS[0], sections, "model-b", 768)[0]["_id"]
    assert (first[0]["page_start"], first[0]["page_end"]) == (4, 5)
