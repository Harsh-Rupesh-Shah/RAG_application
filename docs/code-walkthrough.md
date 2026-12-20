# Code walkthrough (phases 1 to 3)

Every file in `src/regassist/`, line by line. `L12` means line 12. Line numbers match
the code at phase 3B run 2. Concepts are in [phase-1.md](phase-1.md) (embeddings,
cosine similarity, HNSW) and [phase-2.md](phase-2.md) (evaluation metrics).

Read in this order: [the flow](#the-flow), then the files in the order they are used.

## Python used in this code

| Syntax | Meaning |
|---|---|
| `def f(x: str) -> int:` | A function. `: str` and `-> int` are type hints: notes for readers and editors, not enforced |
| `"""text"""` | A multi-line string. Placed first in a file or function, it is its documentation |
| `f"page {n}"` | f-string: the value of `n` is inserted into the text |
| `[x * 2 for x in items if x > 0]` | List comprehension: build a list in one line |
| `{...}` with `key: value` | A dictionary |
| `items[1:]`, `items[-1]`, `items[a:b]` | All but the first; the last; from `a` up to, not including, `b` |
| `a or b` | `a` if it is non-empty, otherwise `b` |
| `x if condition else y` | One-line if/else |
| `raise`, `try`, `except` | Signal an error; attempt something; handle the error |
| `@dataclass` | Writes the boilerplate for a class that mainly holds values |
| `yield` | Hands back one value and pauses; the function resumes for the next one |
| `lambda: f()` | A small unnamed function, used to run `f()` later |

## The flow

### A. Ingestion (run once; safe to repeat)

```
ingest.main()
 ├─ require_settings()                    config.py   read .env
 ├─ for each of 4 documents: chunks_for()
 │    ├─ read_pages()                     parse.py    PDF -> text per page
 │    ├─ clean_lines()                    parse.py    remove headers and footers
 │    ├─ split_sections()                 parse.py    group lines by article
 │    ├─ check the section count          stop if parsing went wrong
 │    └─ build_chunks()                   chunk.py    300-word pieces with ids
 ├─ for each document: store_document()
 │    ├─ ask MongoDB which ids exist
 │    ├─ embed() 20 new chunks at a time  gemini.py   text -> 768 numbers
 │    ├─ insert them                      store.py    binary vectors
 │    └─ delete outdated chunks
 └─ ensure_vector_index()                 store.py    make vectors searchable
```

### B. Chat (every question)

```
chat.main()
 ├─ settings, Gemini client, MongoDB collection
 ├─ check: index ready, same embedding model
 └─ loop: answer()
      ├─ embed_query()      question -> 768 numbers
      ├─ vector_search()    5 closest chunks
      ├─ build_prompt()     numbered sources + question
      ├─ generate()         Gemini writes the answer
      └─ print answer, sources, tokens, time
```

### Your first question, traced

"What AI practices does the AI Act prohibit ?"

1. The question got the prefix `task: question answering | query:` and became 768 numbers.
2. MongoDB returned three chunks of Article 5 (0.914, 0.904, 0.897) and two preamble
   chunks (0.896, 0.889).
3. The prompt held those five texts. With the instructions it was 2230 tokens.
4. Gemini wrote 833 tokens in 3.3 s. Retrieval took 0.7 s.

## config.py: settings

- **L1** `import os`: access to environment variables.
- **L2** `dataclass`: used on L11.
- **L3** `Path`: file paths as objects.
- **L5** `load_dotenv`: reads a `.env` file.
- **L7** `ROOT`: `__file__` is this file's path; `resolve()` makes it absolute;
  `parents[2]` goes up past `regassist` and `src` to the `RAG` folder.
- **L8** `DATA_DIR`: `/` joins paths, giving `RAG/data`.
- **L11** `@dataclass(frozen=True)`: generate the constructor and forbid later changes.
- **L12-18** `Settings`: the six values the program needs. `judge_model` was added in
  phase 2.
- **L21** `get_settings`: builds a `Settings` object.
- **L22** copies the lines of `.env` into environment variables, without overwriting
  ones that already exist.
- **L23-31** `os.getenv(name, "")` reads a variable, or `""` if absent.
  `os.getenv(name) or "default"` also uses the default when the value is blank. L30
  picks the model that grades answers.
- **L34-35** `require_settings`: the strict version, with its description.
- **L36** reads the settings.
- **L38** the three values that have no safe default.
- **L39** for each name, `getattr` reads that field; empty ones are collected in
  capitals, as they appear in `.env`.
- **L40-41** if anything is missing, stop the program with a message naming it.
- **L42** otherwise return the settings.

## parse.py: PDF to sections

- **L1** description of the file.
- **L3** `re`: regular expressions, which are text patterns.
- **L4, L6** `dataclass`, and `PdfReader` from `pypdf`.
- **L9-17** `Document`: facts about one source file. `first_page: int = 1` has a default.
- **L20-40** `DOCUMENTS`: one `Document` per PDF; L32-39 are the three lookalike laws added
  in phase 3. Values are in the field order: id,
  path, short name, citation title, style, expected heading count, first page.
- **L43-48** `NOISE`: a pattern per style for header and footer lines. In a pattern,
  `( )?` means optional, `\.` a real dot, `|` or, `\d+` digits, `\S+` non-space
  characters, `.*` anything.
- **L51-54** `Section`: a name and a list of `(line text, page number)` pairs.
- **L57-58** `read_pages`: open the PDF and return one string per page; `or ""` covers
  a page with no text.
- **L61** `clean_lines`: takes the page strings and returns clean lines.
- **L62** start with an empty list.
- **L63** loop over pages; `enumerate(..., start=1)` also gives the page number.
- **L64-65** `continue` skips pages before `first_page`.
- **L67** `re.sub` deletes each soft hyphen (`\xad`) and the whitespace after it, which
  rejoins split words. `replace` turns non-breaking spaces into normal ones.
- **L68** split the page at newlines, `strip()` surrounding spaces, drop empty lines.
- **L69-70** in DPDP, a first line made only of digits is the page number; remove it.
- **L71** keep each line, paired with its page, unless the **whole** line matches the
  noise pattern.
- **L72** return the list.
- **L75-76** `heading_title`: collects the title that follows a heading.
- **L77** start with an empty title.
- **L78** look at up to four lines; `_` ignores the page number.
- **L79** the line is a continuation if it starts in lower case (`text[:1]` is the
  first character), or the title so far ends in a word like "of". `\b` marks a word
  edge and `$` the end of the text.
- **L80-81** once we have a title and the line is not a continuation, stop (`break`).
- **L82** otherwise add the line to the title.
- **L83** return it.
- **L86-87** `split_sections`: returns the sections and the numbered heading count.
- **L88** text before the first heading belongs to `Preamble`.
- **L89** `count`: numbered headings seen.
- **L90** `in_appendix`: becomes true at the first NIST appendix.
- **L91** loop over lines; `i` is the position.
- **L92** the next line's text, or `""` on the last line.
- **L93** `name = None` means "not a heading" until proven otherwise.
- **L94-95** EU style: is the whole line `Article` and a number? `(\d+)` captures the number.
- **L97** accept it only if it is the next number (`article[1]` is the captured text).
- **L98-99** count it and name the section with its title.
- **L100-101** a line like `ANNEX III`; `split()[1]` takes `III`.
- **L102-103** India style: does the line start with a number, a dot and a capital letter?
- **L104-105** again require the next number.
- **L106** join this and the next line, cut at the `.—` after the title, keep the first part.
- **L107** name the section.
- **L108-111** two unnumbered parts of the DPDP file.
- **L112-114** NIST style: match `1.`, `3.1` or `1.2.1` followed by a title. `(?: )`
  groups without capturing. Inside appendices the match is switched off.
- **L115** is the line `Appendix A:`?
- **L116-118** count a numbered heading; `rstrip('.')` removes a trailing dot.
- **L119-121** enter appendix mode and name the section.
- **L122-123** the summary heading.
- **L124-125** if this line was a heading, start a new section.
- **L126** add the line to the latest section (`sections[-1]`).
- **L127** return the sections that have lines, plus the count.

## chunk.py: sections to chunks

- **L1** description.
- **L3** `hashlib`: fingerprints (hashes).
- **L4, L6** regular expressions, and the two classes from `parse.py`.
- **L8-9** window size and overlap, in words.
- **L12** `windows`: cuts a list into overlapping pieces.
- **L13** first piece starts at 0.
- **L14** loop while there are items; an empty list produces nothing.
- **L15** hand back the next piece.
- **L16-17** if that piece reached the end, finish.
- **L18** move forward 250 (300 minus 50).
- **L21-23** `embedding_text`: the exact string sent to the embedding model.
- **L26** `build_chunks`: returns a list of chunk dictionaries.
- **L27** keyed by id, so identical chunks are stored once.
- **L28** for each section:
- **L30** for each line, then each word in it: `\S+\s*` is a word with the space after
  it. Adding `"\n"` keeps line breaks. Each word is paired with its page.
- **L31** for each window of words:
- **L32** `join` glues the words back into text.
- **L33** add the title prefix.
- **L35** SHA-256 turns model, size and text into a 64-character id. `encode()`
  converts text to bytes.
- **L36-46** the chunk. `window[0][1]` is the page of the first word, `window[-1][1]`
  of the last.
- **L47** return the chunks.

## gemini.py: calls to Gemini

- **L1** description.
- **L3-5** tools for JSON, patterns and waiting.
- **L7-9** the web library underneath it (for its network errors), Google's library, its error classes and its data types.
- **L11** vector size.
- **L12** error codes worth retrying: too many requests (429) and server errors.
- **L15-16** our own error type; `pass` means it adds nothing to a normal error.
- **L19-20** `make_client`: connect with the API key; give up on a request after 90 s
  (the unit is milliseconds).
- **L23** `with_retry`: takes a function `call` and runs it up to 8 times.
- **L24** `attempt` counts 0 to 7.
- **L25-26** run it; on success, return at once.
- **L27-32** no reply at all (dropped connection, timeout): wait 5, 10, 20, 40, then 60 s and
  try again. Added in 3C, after two long runs stopped this way.
- **L33** catch errors from the API.
- **L34-35** errors like 400 will not fix themselves; `raise` passes them on.
- **L36** turn the error details into text so they can be searched.
- **L37-38** a daily limit cannot be waited out; raise our error. `from error` keeps
  the original attached.
- **L39-40** no attempts left: pass the error on.
- **L42** look for the wait time Google suggests.
- **L43** use it plus 1 s; otherwise wait 5, 10, 20, 40, then at most 60 s
  (`2**attempt` is 2 to the power of `attempt`).
- **L44** say what is happening; `flush=True` prints immediately.
- **L45** wait, then the loop tries again.
- **L48** `embed`: texts in, one vector per text out.
- **L51** wrap every text in its own `Content` object (otherwise they merge into one vector).
- **L52** ask for 768 numbers.
- **L53** call the API through `with_retry`. The `lambda` delays the call so it can be repeated.
- **L54** take the numbers from each result.
- **L55-56** fail loudly if the count is wrong.
- **L57** return the vectors.
- **L60-62** `query_text`: the question with the prefix the embedding model expects.
  Evaluation uses it too, as part of the cache key.
- **L65-66** `embed_query`: embed that text and return the only vector (`[0]`).
- **L69-70** `generate`: asks a model. `schema=None` means the argument is optional.
- **L71** the system instruction holds the standing rules.
- **L72-74** with a schema, the model must reply with JSON of that exact shape.
- **L76-79** `call`: note the time, ask the model, return the response and the seconds taken.
- **L81** run `call` with retries. Time spent waiting on rate limits is not counted.

## store.py: MongoDB

- **L1** description.
- **L3** `time`: waiting.
- **L5-8** certificate bundle, MongoDB binary type, client, and index model.
- **L10-11** the settings class and vector size from our files.
- **L13-14** collection and index names.
- **L17** `get_collection`.
- **L19** create the client; `tlsCAFile` fixes certificate checking; wait up to 10 s to
  find the server. It connects when first used.
- **L20** pick the database, then the `chunks` collection.
- **L23-25** `to_binary`: pack the vector as 32-bit floats.
- **L28-29** `index_ready`: look up our index; `any` is true if it reports `queryable`.
- **L32** `ensure_vector_index`: create if needed, then wait.
- **L33** an empty list means the index does not exist.
- **L34-35** index the `embedding` field: 768 dimensions, cosine similarity.
- **L36** ask Atlas to build it.
- **L37** report it.
- **L38** the latest time we will wait until. `monotonic` is a clock that never jumps back.
- **L39** repeat until ready.
- **L40-41** too long: stop with advice.
- **L42** check again in 5 s.
- **L45** `vector_search`: returns the closest chunks.
- **L46** the search description: index, field, question vector, number of results.
- **L47-48** exact mode compares every vector.
- **L49-50** normal mode examines 20 candidates per wanted result.
- **L51** `aggregate` runs a pipeline of stages; `list` collects the results.
- **L52** stage 1: search.
- **L53** stage 2: add the similarity score to each result.
- **L54** stage 3: drop the vector, which we do not need back.

## ingest.py: runs ingestion

- **L1** description, also shown by `--help`.
- **L3** `argparse`: command-line options.
- **L4, L6-7** timing, API errors, and MongoDB's update operation.
- **L9-12** our other files.
- **L14** chunks per embedding request.
- **L17** `chunks_for`: one document from PDF to chunks.
- **L18** full path of the file.
- **L19-20** stop if it is missing.
- **L21** read and clean.
- **L22** split into sections.
- **L24-26** wrong heading count means a bad parse: stop.
- **L27** return the chunks.
- **L30-31** `store_document`: saves one document's chunks.
- **L32** all current ids.
- **L33** which of them are already stored (`$in`: any of this list). A `set` makes
  lookups fast.
- **L34** the chunks still missing.
- **L35** step through them 20 at a time.
- **L36** the current batch.
- **L37** their embedding strings.
- **L38** get vectors.
- **L40** `zip` pairs each chunk with its vector; `{**c, ...}` copies the chunk and adds
  the vector; `insert_many` saves the batch.
- **L41** progress.
- **L42-45** for chunks that already existed, overwrite every field except `_id`
  (`$set`), all in one request.
- **L47** delete this document's chunks whose id is not current (`$nin`: not in the list).
- **L48-49** report deletions.
- **L50** how many were new.
- **L53** `main`: the whole run.
- **L54-56** define and read the `--dry-run` option.
- **L57** a dry run needs no secrets.
- **L60** chunk every document first.
- **L61-65** print statistics. `{x:12}` pads to 12 characters; `:.0f` shows no
  decimals. The `{... for c in chunks}` set keeps unique section names.
- **L66** total chunks.
- **L67-68** a dry run ends here.
- **L70-71** connect to Gemini and MongoDB.
- **L72-73** start the timer and counter.
- **L74-77** store each document and add up new chunks.
- **L78-80** daily quota: explain and stop.
- **L81-82** any other Gemini error: explain and stop.
- **L83** build or check the index.
- **L84-85** summary.
- **L88-89** run `main` when started with `python -m`, not when merely imported.

## chat.py: questions and answers

- **L1** description.
- **L3-4** command-line arguments and timing.
- **L6-8** error classes for network, Gemini and MongoDB problems.
- **L10-11** our files.
- **L13** chunks retrieved per question.
- **L15-22** `SYSTEM`: the rules the answer model must follow.
- **L25** `build_prompt`.
- **L26-27** number each hit from 1 and format it as `[n] document | section` plus its
  text; `join` separates them with blank lines.
- **L28** sources first, question last.
- **L31** `answer`: handles one question.
- **L32** start timing.
- **L33** embed the question.
- **L34** search.
- **L35-37** nothing returned: advise and leave.
- **L38** note when retrieval ended.
- **L39** generate the answer. `generate` also returns a duration, which `_` ignores.
- **L40** print it, or a notice if empty.
- **L41** for each source:
- **L42-43** show `p. 5` for one page or `pp. 5-6` for two; `\` continues the line.
- **L44** print number, score to 3 decimals, document, section, pages.
- **L45** token counts reported by Gemini.
- **L46-48** print tokens and the two durations.
- **L51** `main`.
- **L52-54** settings and connections.
- **L55-56** no searchable index: stop.
- **L57** which embedding models made the stored vectors.
- **L58-59** they must be exactly the one in `.env`.
- **L61** words typed after the command (`sys.argv[1:]`) become a single question.
- **L62-64** otherwise print the welcome text.
- **L65** loop until told to stop.
- **L67** use the command-line question, or ask for one.
- **L68-69** empty, `exit` or `quit` ends the program.
- **L70** answer it.
- **L71-72** Ctrl+C or Ctrl+D ends quietly.
- **L73-74** service errors print (first 600 characters) and the loop continues.
- **L75-76** in single-question mode, exit with a failure code.
- **L77-78** single-question mode ends after one answer.
- **L81-82** run `main` when started as a program.

## evaluate.py: scoring (phase 2)

- **L1** description, also shown by `--help`.
- **L3-10** options, hashing, JSON, patterns, statistics, timing, dates, and `Literal`
  (a value limited to listed choices).
- **L12-15** error classes, and `BaseModel` for describing data shapes.
- **L17-22** our own files. Evaluation reuses chat's prompt and search, so it tests the
  real system.
- **L24-26** the three question files (`lookalike` added in phase 3) and where results are written.
- **L27** depth of the second search.
- **L28** the refusal sentence that chat's instructions ask for.
- **L29** points per grade.
- **L31-42** `JUDGE_SYSTEM`: the grading rules given to the judge model.
- **L45-48** `KeyPoint`: one point of the reference answer, what the answer says about
  it, and whether it is the same, missing or changed.
- **L51-55** `Claim`: one statement in the answer, the closest source text, how they
  differ, then yes or no. Asking for the difference first makes the judge compare
  before deciding.
- **L58-61** `Verdict`: the full reply the judge must return.
- **L64-66** `supported`: yes only if the judge said yes **and** named no difference.
  `strip` removes spaces, dots and quotes around the word.
- **L69-70** `judged_correctness`: turns the verdict into a grade.
- **L71** the status of every key point.
- **L72-73** anything changed, or nothing right: incorrect.
- **L74-75** something missing, or any unsupported claim: partial.
- **L76** otherwise correct.
- **L79-82** `citations_ok`: the pattern finds `[1]` or `[1, 2]`; at least one number is
  needed and all must be between 1 and 5.
- **L85-86** `normalise`: collapse whitespace and ignore capitals.
- **L89-90** `contains`: same document **and** the quote appears in the chunk text.
- **L93-95** `evidence_ranks`: for each piece of evidence, the position of the first
  result that contains it.
- **L98-101** `wrong_law` (phase 3): the documents that hold evidence are the right ones; every
  other result counts as wrong. `sum` of true/false values counts the trues. 2 of 5 gives 0.4.
- **L104** `retrieval_scores`: turns ranks into numbers.
- **L105** the ranks that were found.
- **L107-109** `hit`: found anything. `recall`: share found. `complete`: found all.
- **L110** reciprocal rank: 1 divided by the best position.
- **L111** recall in the deeper search.
- **L115-117** `load_questions`: read one file or both, tagging each question with its set.
- **L120-124** `check_questions`: collect problems, starting with repeated ids.
- **L126-127** unanswerable questions must have no evidence; all others must have some.
- **L128-129** every key-fact pattern must match the reference answer, which catches a
  wrongly written pattern before it costs a run.
- **L130** `check_questions` ends: an empty list means the questions themselves are fine.
- **L133-136** `missing_quotes` (phase 3): every quote no single chunk contains. For the baseline
  that means a broken question; for another strategy it means the strategy cut the quote in two.
- **L139-140** `cached`: avoid paying twice for the same work.
- **L141** one hash of all the inputs; `\x1f` separates them.
- **L142-144** return a saved value if there is one.
- **L145-147** otherwise run `make`, save, return. If `make` fails, nothing is saved.
- **L150-152** `judge`: ask the judge model and check the reply fits `Verdict`.
- **L155-156** `judge_prompt`: sources and question, then reference, then the answer.
- **L159** `grade`: grades one answer.
- **L160** can this question be answered from the documents?
- **L161** the refusal sentence and the answer, both lower-cased, with quotes, stars and
  dots trimmed.
- **L162-163** a refusal is the bare sentence, or, for an answerable question, any reply
  that opens with it.
- **L164-167** a refusal is graded by rule: right only if unanswerable.
- **L169-171** otherwise ask the judge, cached by model, rules, reply shape and prompt.
- **L172-174** drop the refusal sentence if the judge listed it as a claim: saying "I don't know"
  states nothing about the law, so it cannot be unsupported (fixed in 3C).
- **L175-178** the code derives the grade and faithfulness, and keeps the verdict so you
  can read it.
- **L180-181** key facts: every pattern must appear in the answer. `None` if the
  question has no patterns.
- **L182** citations are required for answered, answerable questions.
- **L183-184** record refusal and points.
- **L185-186** `passed`: correct, fully supported, facts present and citations valid.
- **L187** return the grade.
- **L190-194** `search` (phase 3): normal search, or for parent-child (run 5) search 4 times as
  many children and keep the first k distinct parents (`expand`, in `strategies/parent/`).
- **L197-202** `evaluate_question`: get the question vector, from the cache or Gemini.
- **L203-205** pick the strategy's collection (`chunks` for the baseline) and search it; this is
  exactly what the answer model will get.
- **L206-210** start the result row. `context_words` (phase 3) counts the words of the five
  chunks, which is the text the answer model will read.
- **L211-212** compare with exact search.
- **L213-217** if there is evidence, search 20 deep, score both, and add the wrong-law share.
- **L218-219** retrieval-only mode ends here.
- **L221** the same prompt chat would build.
- **L223-227** ask the answer model; keep text, duration and token counts.
- **L229** cached by model, instructions and prompt.
- **L230-233** add the answer and grade to the row.
- **L236-238** `mean`: average of one field, skipping missing values.
- **L241-244** `summarise`: group rows: all, then each set, then each type.
  `dict.fromkeys` keeps unique names in order.
- **L245-251** average every score in every group, including wrong law and words sent.
- **L252-253** rows that have a grade.
- **L254-256** `tally`: how many passed a check, out of how many it applied to.
- **L258-264** overall checks, tokens and answer time.
- **L267-269** `scorecard`: build the text; `show` prints `-` for a missing number.
- **L271-275** table columns; answer columns appear only if answers were graded.
- **L276-279** header and one row per group. `:>9` right-aligns in 9 characters.
- **L280-288** the overall lines, starting with the words sent per question.
- **L289-292** questions where some evidence was missed.
- **L293-301** every answer that did not pass, with all its reasons.
- **L302** join the lines.
- **L305-318** `JUDGE_CASES`: six made-up cases, one correct and five with a known fault.
- **L321-322** `check_judge`: test the examiner.
- **L323-327** grade each case without the cache.
- **L328-330** count it right if the judge accepts exactly the correct answer.
- **L331** the judge's score out of 6.
- **L334-343** options. Only one mode at a time; `--set` picks the questions; `--label`
  names what the run tests, for the experiment log; `--strategy` (phase 3) picks which
  chunking to search.
- **L345** only `--check` needs no secrets.
- **L346-348** judge test, then stop.
- **L350-351** load the questions and build the chunks of the chosen strategy.
- **L352-354** check the questions. Missing quotes stop the run only for the baseline.
- **L355-357** stop on problems, otherwise report the counts.
- **L358-360** list quotes this strategy cut in two; they count as misses.
- **L361-362** `--check` ends here.
- **L364-365** warn if the model would grade itself.
- **L366-367** connect.
- **L369-377** the strategy's own collection must match the current chunks and have a ready
  index; the message names the command that fixes it. Contextual chunks are compared by
  `base_id`, because their own ids include the model-written note.
- **L379** for parent-child, build the child-to-parent map once.
- **L380-385** evaluate one by one, showing progress.
- **L386-389** on quota or service errors, stop; finished calls stay cached.
- **L391-392** summarise and print.
- **L393-398** record the settings behind these scores: label, documents, strategy and more.
- **L399-404** save everything to a dated file.
- **L407-408** run `main` when started as a program.

## experiments.py: the experiment log (phase 3)

- **L1** description. This file reads saved result files only: no API, no database.
- **L10** where the log is written.
- **L11-12** the scores shown, as `field in the result file: column title`.
- **L13** the two pass/fail fields that `--compare` checks question by question.
- **L16-17** `load`: read one result file.
- **L20-23** `show`: `-` for a score the run did not measure; whole words for `words sent`,
  two decimals for everything else.
- **L26-31** `log_table`: title, note and table header. `"---|" * 13` repeats the divider.
- **L32** read every run.
- **L33-34** runs saved by the first evaluator have no `groups`; keep a list of them.
- **L35-37** skip those.
- **L38** settings, and the scores of the `all` group.
- **L39** number of documents, or `-` for runs saved before phase 3.
- **L40-42** one table row: file name, label, set, sizes, then every score.
- **L43-44** say how many old runs were left out.
- **L48-49** `changed`: which questions were fixed and which broke.
- **L50** old result per question id.
- **L51** pair it with the new result.
- **L52** keep questions measured in both runs; `bool` turns 1.0/0.0 and True/False into yes/no.
- **L53-54** fixed: no before, yes now. Broken: the opposite.
- **L57-58** `compare`: only columns the new run measured.
- **L59-63** one line per group (all, each set, each type): old score `->` new score.
- **L64-68** for "all evidence found" and "answer passed": list fixed (`+`) and broken (`-`)
  question ids.
- **L69-72** questions that exist only in the new run, such as a new question set.
- **L76-84** with `--compare OLD NEW`, print the comparison; otherwise rewrite
  `docs/experiments.md` from every file in `eval/results/`, oldest first (file names start
  with the date).

## strategies/: chunking strategies (phase 3)

New in 3B. All phase 3 chunking code lives in this folder, one sub-folder per method, so
each method can be read on its own. Phase 1 files are not changed: this code calls them.
Concepts are in [phase-3.md](phase-3.md#3b-comparing-ways-to-cut-the-text).

```
strategies/
├── __init__.py        the list of strategies, and building the chunks of one
├── cleanup.py         parsing clean-up (method D), shared by every new method
├── ingest.py          stores one splitting strategy in its own collection
├── sentence/          run 2: sentence-aware chunking (method C)
│   ├── __init__.py    what the method is (description only)
│   └── splitter.py    its code
├── structure/         run 3: structure-aware chunking (method E)
│   ├── __init__.py    what the method is (description only)
│   └── splitter.py    its code
├── parent/            run 5: parent-child retrieval (method F)
│   ├── __init__.py    what the method is (description only)
│   └── parents.py     its code
└── contextual/        run 6: contextual chunking (method H)
    ├── __init__.py    what the method is (description only)
    ├── context.py     the notes and how they change a chunk
    └── ingest.py      writes the notes, embeds and stores
```

A new way of splitting means one new folder and one entry in `SPLITTERS`.

### strategies/\_\_init\_\_.py: the list of strategies

- **L1-11** description: every strategy and file in the folder.
- **L16-21** phase 1 code it reuses (Gemini's vector size, the baseline `chunks_for`, the chunk
  header), the shared clean-up, and each method's splitter.
- **L23** `SPLITTERS` maps a strategy name to its splitter.
- **L24-25** `REUSES`: strategies that search another strategy's stored chunks (parent-child
  searches the structure chunks).
- **L26-28** `SAME_TEXT`: contextual has the structure chunks' text but its own vectors and
  collection. `STRATEGIES` lists every name, starting with the baseline `window`.
- **L31-45** `make_chunks`: the same as phase 1's `build_chunks`, with the splitter as a
  parameter. Fields and id rule are identical, so the same text always gets the same id.
- **L48-52** `chunks_for`: a reusing strategy gets the chunks it reuses; the baseline comes from phase 1 unchanged; other strategies use the
  cleaned sections and their own splitter.
- **L55-59** `collection_name`: `chunks` for the baseline, `chunks_<name>` for the others; a
  reusing strategy uses the collection of the strategy it reuses.

### strategies/cleanup.py: parsing clean-up

- **L1-4** description: the three phase 1 weaknesses this fixes.
- **L12** `RECITALS`: how many recitals each EU law has. The clean-up must find exactly these.
- **L13** `HEADING`: a chapter or section heading line, such as `CHAPTER II` or `Section 1`.
- **L16-21** `drop_footnotes`: removes the footnote block at the bottom of each page.
- **L22** `last`: the number of the last footnote seen, because some laws count footnotes
  through the whole text.
- **L23-24** go page by page; `dict.fromkeys` lists each page number once, in order.
- **L25** every line on the page that starts like `(3) Capital...`, with its position and number.
- **L26** by default nothing on the page is a footnote.
- **L27-28** try each numbered line as the start of the block, earliest first; `numbers` are
  the numbers from there to the page end.
- **L29** the block starts at 1 or continues the last footnote, and has no gap.
- **L30** its first number appears earlier on the page as a marker, like `Committee (1)`.
  `\S ` means "after some text and a space", so a line that merely starts with `(1)` does not count.
- **L31-32** found: the block starts here; remember its last number.
- **L33** keep the lines before the block.
- **L37-45** `split_recitals`: walk the preamble's lines; a line `(n) ...` starts recital n only
  if n is the next number. `len(parts)` is that number, because `parts` holds the
  Preamble plus the recitals so far. Empty parts are dropped; the articles follow unchanged.
- **L48-55** `drop_headings`: look for a heading only in a section's last 6 lines, and cut from
  it to the end. A heading at position 0 would open a section, so it is left alone.
- **L58-74** `clean_sections`: phase 1 parsing with the clean-up in between. Footnotes go
  before sections are split (L64-65); the article count check is the phase 1 one (L67-68);
  recitals are split and counted for EU laws (L69-73); headings go last.

### strategies/sentence/: sentence-aware chunking

`__init__.py` holds only the description of the method. The code is in `splitter.py`:

- **L5** the size, overlap and word windows from phase 1.
- **L8** `ABBREVIATIONS`: words ending in a full stop that do not end a sentence.
- **L10** `UNIT_START`: what a new sentence or list item can start with: `(a)`, `(12)`, `2.`, a
  capital letter, an opening quote or a bullet.
- **L13-23** `units`: cut a list of `(word, page)` pairs into sentences and list items.
- **L17** the word and the next one, without spaces.
- **L18-19** a word can end a unit if it ends in `.`, `;` or `:`, is not an abbreviation, and is
  not a paragraph number like `1.` at the very start of a unit.
- **L20-22** cut if the next word can start a unit.
- **L23** add what is left after the last cut.
- **L26-50** `sentence_windows`: pack units into chunks of at most 300 words.
- **L28** `current` holds the units of the chunk being built. `fresh` says whether it holds
  anything new; a chunk of only overlap is never output.
- **L34-41** the next unit does not fit: output the chunk, then start the next one with the
  last whole units that fit in 50 words (the overlap).
- **L42-43** if even the overlap plus this unit is too big, drop the overlap.
- **L44-46** a single unit over 300 words falls back to phase 1 word windows.
- **L47-48** otherwise add the unit.
- **L49-50** output the last chunk if it holds anything new.

### strategies/structure/: structure-aware chunking

`__init__.py` holds only the description of the method. The code is in `splitter.py`:

- **L5-6** phase 1's size and overlap, and run 2's sentence windows for the fallback.
- **L9** `PARAGRAPH`: `2.` or `(2)`, the two ways a numbered paragraph starts.
- **L11** `POINT`: `(a)`, `(b)`, `(iv)`.
- **L12** `LEAD_WORDS`: a paragraph's opening words are repeated before its points only if
  they are this short.
- **L15-16** `line_start`: a word starts a line if the word before it ended with a line break.
- **L19-21** `split_at`: cut a word list at the given positions, dropping empty parts.
- **L24-36** `paragraphs`: cut before each numbered paragraph at the start of a line.
- **L28-29** a candidate: a line that starts with a paragraph number.
- **L30-31** which kind (`2.` or `(2)`) and its value.
- **L32-34** cut only if it is the next number of its kind; the first may be any number,
  because Indian sections put `(1)` on the heading line.
- **L36** the first cut is dropped, so the heading stays with paragraph 1.
- **L39-45** `points`: the paragraph's opening words, and its points.
- **L48-57** `pack`: join whole pieces into chunks of at most `size` words, each starting
  with `lead`; a piece is never split here.
- **L60-78** `split_long`: a paragraph over the size.
- **L62-65** without points, fall back to sentence windows.
- **L66-67** repeat the opening words only if short; otherwise they are packed like a point.
- **L68** the room left for points once the opening words are counted.
- **L70-72** pieces that fit wait to be packed.
- **L74-77** a piece too long even alone: first output what waits, so the order is kept, then
  cut the piece by sentences, each part led by the opening words. The overlap is capped at
  half the room, or the word windows would step backwards forever.
- **L78** output what is left.
- **L81-90** `structure_windows`: short paragraphs are collected and packed together; a long
  one first flushes the collected ones (order is kept), then is split on its own.

### strategies/parent/: parent-child retrieval

`__init__.py` holds only the description of the method. The code is in `parents.py`:

- **L5** `PARENT_WORDS`: 800, so 97% of sections are sent whole.
- **L8-23** `build_parents`: map every child chunk to its parent.
- **L12** `groupby` walks the chunks one section at a time; they arrive in document order.
- **L13-18** fill blocks of consecutive chunks; start a new block when the next chunk would take
  it over 800 words. A section that fits is one block, the whole section.
- **L19-22** each block becomes a parent: the first child's fields, its own id, the last page,
  and the children's text joined. Every child points to its parent.
- **L26-33** `expand`: walk the hits best first; `setdefault` keeps a parent only the first time,
  with its best child's score; stop at k parents.

### strategies/ingest.py: stores a strategy

It does for one strategy what `regassist/ingest.py` does for the baseline, using its functions.
Run it with `uv run python -m regassist.strategies.ingest --strategy sentence`.

- **L1-6** description and the command.
- **L15** phase 1's `store_document`, reused as it is: it embeds what is new, refreshes
  metadata and removes outdated chunks, all inside the collection it is given.
- **L20-33** `copy_known_vectors`: avoid embedding text that is already embedded.
- **L23-24** the chunks not yet in the target collection.
- **L26-28** look in every other collection named `chunks` or `chunks_...` (never in the
  evaluation caches); stop once nothing is missing.
- **L29** fetch only the vectors of the missing ids.
- **L30-32** insert the new chunk with the found vector, and stop looking for it (`pop`).
- **L37-43** options: the strategy is required. `window` is not allowed here, because phase 1's
  ingest owns the baseline; `parent` needs no ingest and `contextual` has its own.
- **L45-52** parse everything first and print the same table as phase 1's ingest.
- **L53-62** a dry run also counts, for every other strategy, the chunks identical to one of
  its chunks, and how many are left to embed. That shows the quota needed before spending any.
- **L64-66** connect to the strategy's own collection.
- **L69-73** per document: copy known vectors, then let phase 1's code embed the rest.
- **L74-78** quota and service errors stop the run; finished batches are kept.
- **L79** phase 1's index function creates `vector_index` on the new collection and waits for it.
- **L80-81** totals.

### strategies/contextual/: contextual chunking

`__init__.py` holds only the description of the method. `context.py`:

- **L10** `BATCH`: 20 chunks per model call.
- **L11** `OPENING_WORDS`: how much of the document's beginning the model sees with every batch.
- **L13-18** `SYSTEM`: the instructions for writing a note.
- **L21-27** `Note` and `Notes`: the reply shape the model must follow.
- **L30-35** `numbered_notes`: sort the notes by passage number and insist on exactly 1 to n,
  none empty. A missing number would otherwise shift notes onto the wrong chunks.
- **L38-39** `contextual_text`: what gets embedded: the usual header, then note, then chunk text.
- **L42-44** `add_context` works on one document's chunks.
- **L45-46** the document's first 800 words, skipping recitals: title, subject and scope.
- **L47-52** build one prompt per batch of 20, with numbered passages.
- **L53-59** each chunk gets its note (`context`), remembers its old id (`base_id`) and gets a new
  id from the new embedded text. The `text` field is not changed.

`ingest.py`, run with `uv run python -m regassist.strategies.contextual.ingest`:

- **L25-37** `write_notes`: ask the model once per batch and cache the checked reply in
  `context_notes`. A rejected reply is asked for again, up to 3 times; only a good one is cached.
- **L40-57** `store_chunks`: phase 1's `store_document` with one change, the embedded text.
- **L60-66** options: `--dry-run` counts the work; `--notes-only` stops before embedding.
- **L68-73** structure chunks of every document, and the number of calls and embeddings.
- **L75-79** connect to `chunks_contextual`.
- **L80-90** per document: write notes, then either show two samples or embed and store.
- **L91-95** quota, service and connection errors stop the run; progress is kept.
- **L96-101** create the vector index and report totals.

## Tests

Run with `uv run pytest`. They use no network. `assert x` fails the test if `x` is
false; `monkeypatch` temporarily replaces something for one test.

| Test | What it does |
|---|---|
| `test_environment_overrides_defaults` | Sets one variable, blanks another; expects the set value and the default |
| `test_evidence_needs_the_right_document_and_ignores_line_breaks` | A quote in the wrong document does not count |
| `test_retrieval_scores` | Checks hit, recall and reciprocal rank on known ranks |
| `test_wrong_law_counts_results_from_documents_without_evidence` | Two right laws, three results from others in five: 0.4 |
| `test_question_sets_shape` | Three sets (49, 43, 28), unique ids, short quotes, key-fact patterns match references |
| `test_every_quote_is_in_the_documents` | Every quote exists in a chunk; skipped without the PDFs |
| `test_cache_runs_work_once_per_input` | Same inputs run once |
| `test_exact_refusal_is_graded_without_the_judge` | Refusals are graded by rule |
| `test_code_decides_the_grade_from_the_judges_points` | Six verdicts, each with the grade the code must give |
| `test_citations` | Accepts real source numbers only |
| `test_a_correct_verdict_still_fails_without_the_key_fact_or_a_citation` | A lenient judge cannot pass a wrong number or an uncited answer |
| `test_summary_and_scorecard` | Averages and printed output |
| `test_compare_lists_fixed_broken_and_new_questions` | One question fixed, one broken, one only in the new run |
| `test_log_has_a_row_per_run_and_marks_missing_values` | Old runs show `-`, first-version runs are left out |
| `test_missing_secret_stops_with_its_name` | Removes the database name; expects an exit naming it |
| `test_eu_headings_follow_sequence_and_noise_is_dropped` | Feeds fake pages with a quoted `Article 58`; expects only Articles 1 and 2 |
| `test_india_sections_ignore_contents_pages_and_footnotes` | Expects contents pages, footnotes and schedule rows to create no sections |
| `test_windows_overlap_cover_everything_and_leave_no_redundant_tail` | Checks overlap and that no item is lost |
| `test_chunk_ids_are_stable_and_change_with_the_model` | Same input, same id; new model, new id |
| `test_retry_waits_as_told_then_succeeds` | Fake 429 asking for 7 s; expects an 8 s wait, then success |
| `test_a_timeout_is_retried_until_the_attempts_run_out` | A call that always times out waits 5 s and 10 s, then gives up |
| `test_daily_quota_and_bad_requests_are_not_retried` | Expects no waiting |
| `test_old_chunks_survive_a_failed_run_and_go_after_a_full_one` | A fake database fails mid-run; old chunks must remain until a run completes |
| `test_footnotes_go_and_recitals_that_look_like_them_stay` | A page with recitals and footnotes, then a page whose recital continues the footnote count: only the footnotes go |
| `test_recitals_get_sections_in_sequence_only` | An inline `(1)` and an out-of-order `(3)` start no recital |
| `test_trailing_chapter_heading_is_removed` | `CHAPTER II` and its title leave the previous article |
| `test_units_end_at_sentences_and_list_items_but_not_abbreviations` | `1.`, `(a)`, `;` and `p. 5.` handled as described |
| `test_sentence_windows_cut_between_sentences_overlap_by_sentences_and_lose_nothing` | Every chunk ends a sentence, fits, overlaps by one whole sentence, loses nothing; long units fall back to windows |
| `test_same_text_gets_the_same_id_as_phase_1` | `make_chunks` with windows equals phase 1's `build_chunks` |
| `test_vectors_of_identical_chunks_are_copied_not_embedded` | Copies from `chunks` only, never from other collections, and only once |
| `test_paragraphs_cut_at_numbers_in_sequence_and_keep_the_heading` | A stray "5." does not cut; `(1)` has its own sequence; the heading stays with paragraph 1 |
| `test_structure_keeps_a_short_section_whole_and_never_splits_a_paragraph_that_fits` | Whole section when it fits; whole paragraphs otherwise |
| `test_a_long_paragraph_splits_at_points_each_led_by_its_opening_words` | Points packed, each chunk led by the paragraph's opening words |
| `test_parents_are_whole_sections_or_blocks_of_neighbouring_chunks` | A short section is one parent; a long one becomes blocks within the size |
| `test_expand_sends_each_parent_once_best_first` | Two children of one parent send it once, with the best score; the limit holds |
| `test_the_refusal_sentence_is_not_an_unsupported_claim` | "I don't know" listed by the judge as a claim does not fail the answer |
| `test_contextual_chunks_keep_their_text_and_get_a_note_and_a_new_id` | Two batches; text unchanged, old id kept as `base_id`, new id differs |
| `test_notes_must_cover_every_passage_exactly_once` | Reorders notes; rejects a missing, repeated or empty one |
| `test_a_bad_notes_reply_is_asked_again_and_only_a_good_one_is_cached` | One bad reply then a good one; three bad replies stop, nothing extra saved |
