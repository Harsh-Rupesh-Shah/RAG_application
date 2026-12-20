"""Parent-child retrieval (method F), run 5 of phase 3.

Small chunks are best for searching (one focused meaning per vector); whole articles are best
for answering (a rule arrives with its conditions and exceptions). Parent-child does both:
search the small "child" chunks, then send the answer model each child's "parent":
- the whole section (article, recital, annex) if it has at most 800 words (97% of them);
- otherwise the block of up to 800 words of neighbouring chunks that contains the child.
Several children of one parent send it once, and the next parent fills the place.
The children are the structure-aware chunks of run 3, already stored and embedded, so this
run needs no new embeddings: only what is sent to the answer model changes. Code: parents.py."""
