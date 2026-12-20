"""Run 6, contextual chunking (H): a model writes a short note saying what each structure chunk
is about and whom it covers, and the note is embedded together with the chunk.

Only search changes. The answer model still reads the original text, never the note.

context.py  the prompt, and how a note changes a chunk's embedded text and id
ingest.py   python -m regassist.strategies.contextual.ingest
"""
