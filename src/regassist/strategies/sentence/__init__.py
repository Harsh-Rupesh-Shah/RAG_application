"""Sentence-aware chunking (method C), run 2 of phase 3.

The phase 1 windows cut every 300 words, wherever that lands, so 67% of chunks ended
mid-sentence. This method first splits a section into sentences and list items, then packs
whole ones into chunks of at most 300 words, overlapping by whole sentences.
It runs on the cleaned text from strategies/cleanup.py. Code: splitter.py."""
