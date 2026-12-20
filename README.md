# Tech and AI regulation assistant

A chatbot that answers questions on tech and AI regulation with citations: advanced
RAG first, then an agent. A learning tool, not legal advice.

- Plan: [ROADMAP.md](ROADMAP.md)
- Target design: [architecture-diagram/regulation-rag-architecture.html](architecture-diagram/regulation-rag-architecture.html)
- Documents: [docs/data-plan.md](docs/data-plan.md)
- Earlier incident-based design and cost notes: [incidentiq](architecture-diagram/incidentiq-system-architecture.html), [optimisation.md](architecture-diagram/optimisation.md)

## Setup

Needs [uv](https://docs.astral.sh/uv/) (`brew install uv`).

```bash
uv sync                      # creates .venv from uv.lock
cp -n .env.example .env      # then fill in the values
uv run pytest
```

## Run

```bash
uv run python -m regassist.ingest --dry-run   # parse and chunk only, no API calls
uv run python -m regassist.ingest             # embed new chunks and store them
uv run python -m regassist.strategies.ingest --strategy sentence   # phase 3: another chunking, own collection
uv run python -m regassist.strategies.contextual.ingest          # phase 3: chunks with model-written notes
uv run python -m regassist.chat               # ask questions
uv run python -m regassist.chat "What is a personal data breach?"
```

## Evaluate

```bash
uv run python -m regassist.evaluate --check            # offline: validate the questions
uv run python -m regassist.evaluate --check-judge      # test the grading model
uv run python -m regassist.evaluate --retrieval-only   # search scores
uv run python -m regassist.evaluate --set hard         # search and answer scores, hard questions
uv run python -m regassist.evaluate --label "what changed"   # all question sets, labelled
uv run python -m regassist.evaluate --retrieval-only --strategy sentence   # score another chunking
uv run python -m regassist.experiments                 # rebuild docs/experiments.md from saved runs
uv run python -m regassist.experiments --compare OLD.json NEW.json   # fixed and broken questions
```

Metrics are explained in [docs/phase-2.md](docs/phase-2.md).

Documents go in `data/raw/` (see [docs/data-plan.md](docs/data-plan.md) for file names).
How it works: [docs/phase-1.md](docs/phase-1.md).
Code line by line: [docs/code-walkthrough.md](docs/code-walkthrough.md).

Add a library with `uv add <name>`, or `uv add --dev <name>` for development tools.
