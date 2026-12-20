"""Structure-aware chunking (method E), run 3 of phase 3.

Cuts where the law itself starts a new unit, instead of after a word count:
1. a whole section (article, recital, annex) is one chunk if it fits in 300 words;
2. otherwise whole numbered paragraphs (1., 2. or (1), (2)) are packed together;
3. a paragraph too long on its own is split at its points (a), (b), and every piece repeats
   the paragraph's opening words, so a chunk holding point (c) still says what (c) belongs to;
4. anything still too long falls back to sentence windows (strategies/sentence).
No overlap is needed: each cut falls between two units of the law.
It runs on the cleaned text from strategies/cleanup.py, like run 2. Code: splitter.py."""
