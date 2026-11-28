# Phase 0: project base

Phase 1 renamed the package from `incidentiq` to `regassist`; the old name below is
how it was at the time.

## Goal

A Python project that installs, loads its settings and passes a test. There is no
RAG code yet.

## Layout

```
RAG/
├── .env                  your real keys (ignored by git)
├── .env.example          template with no secrets (committed)
├── .gitignore
├── pyproject.toml        project name, Python version, dependencies
├── README.md             setup steps
├── ROADMAP.md            phases and model choices
├── architecture-diagram/ target design and cost notes
├── data/.gitkeep         documents go here; contents ignored by git
├── docs/                 one explanation file per phase
├── src/incidentiq/
│   ├── __init__.py       empty; makes the folder an importable package
│   └── config.py         reads settings
└── tests/test_config.py
```

## Commands we ran

| Command | What it does |
|---|---|
| `git init` | Creates the repository. Nothing is committed yet |
| `python3 -m venv .venv` | Creates an isolated Python (3.14.7) for this project only |
| `.venv/bin/pip install -e ".[dev]"` | Installs the project and `pytest` |
| `.venv/bin/pytest -q` | Runs the tests: 1 passed |
| `git check-ignore .env .venv` | Confirms git ignores both |

`-e` means editable: Python imports your files directly from `src/`, so code changes
apply without reinstalling. `[dev]` also installs the extra tools listed under
`dev` in `pyproject.toml`.

## Switch to uv

The project first used `venv` and `pip` (table above). It now uses **uv** (0.13.10),
which manages the environment, dependencies and a lock file. Use these commands from
here on.

| Command | What it did |
|---|---|
| `uv python pin 3.14` | Wrote `.python-version`, so uv uses Python 3.14 |
| `uv add pymongo certifi` | Added both to `dependencies`, wrote `uv.lock`, installed them |
| `uv add --dev pytest` | Put `pytest` in `[dependency-groups] dev` |
| `uv sync` | Makes `.venv` match the lock file |
| `uv run pytest` | Runs inside the project environment, no activation needed |
| `uv lock --check` | Confirms the lock file matches `pyproject.toml` |

- `pyproject.toml` states the minimum versions; `uv.lock` records the exact ones.
  Commit both.
- The old `[project.optional-dependencies] dev` was removed. `uv sync` installs the
  `dev` group by default, so `pip install -e ".[dev]"` is no longer used.
- uv warns if another project's environment is activated and ignores it. Run
  `deactivate` to silence this.

## MongoDB connection check

A read-only `ping` succeeded. It first failed with `CERTIFICATE_VERIFY_FAILED`;
passing `tlsCAFile=certifi.where()` to `MongoClient` fixed it. The database name in
`.env` is `regulation_assistant`. No code in `src/` connects yet.

## Decision: embedding model

| Option | Result |
|---|---|
| Qwen via Hugging Face | Rejected: needs bought credits or PRO |
| Qwen on the Mac | Rejected: we want no local model |
| `gemini-embedding-2` | **Chosen**: free tier, uses the same key as the answer model |

Consequences: it needs internet, free-tier text is used to improve Google's products
(use only public or made-up documents), and its vectors cannot be mixed with those of
another model, including `gemini-embedding-001`. Changing models means re-embedding
everything.

Before this decision we also did a dry run (`pip install --dry-run`) for `sentence-transformers`, `numpy`
and `google-genai`. It resolved without errors. Nothing was installed or executed.

## Measured: Gemini vs OpenRouter embeddings

Live calls with the same made-up text of about 1,300 characters, from this Mac. Five
single-text calls and two 20-text calls per provider, so treat it as a smoke test.

| | `gemini-embedding-2` | `nemotron-3.5-embed-1b:free` |
|---|---|---|
| 1 text | 0.77-0.85 s | 0.80-1.13 s |
| 20 texts | 1.73-1.82 s | 0.97-1.40 s |
| Vector size | 768 (requested) | 2048 (default) |
| Free limits, from third-party sites | 100/min, 1,000/day, 30K tokens/min | 20 requests/min, 50/day (1,000/day after buying $10 credits) |

Decision: **Gemini only, with no fallback.** An OpenRouter fallback was planned and then
removed: it needs a second index because vectors from two models cannot be compared.
Cloudflare-hosted Qwen and local Qwen were also considered and not chosen. Vectors will
be cached on disk so unchanged text is never embedded twice.

The first run failed with `CERTIFICATE_VERIFY_FAILED` because this python.org install
had no certificate bundle for `urllib`. Setting `SSL_CERT_FILE=/etc/ssl/cert.pem`
fixed it.

## `pyproject.toml`

The dependency details here describe the first setup; see "Switch to uv" for the
current ones.

- `[build-system]`: `setuptools` turns the folder into an installable package.
- `requires-python = ">=3.12"`: older Python versions are refused.
- `dependencies = ["python-dotenv"]`: the only runtime library so far. Each later
  library is added in the phase that first uses it.
- `testpaths = ["tests"]`: where `pytest` looks.

## The `src/` layout

The code sits in `src/incidentiq/`, not in the root. Tests can then only import the
package once it is installed, which catches packaging mistakes early.

## `config.py`, line by line

| Code | Meaning |
|---|---|
| `ROOT = Path(__file__).resolve().parents[2]` | Starts at `config.py` and goes up: `incidentiq/` (0), `src/` (1), `RAG/` (2). Paths work from any folder you run in |
| `DATA_DIR = ROOT / "data"` | Where documents will live. Not used yet |
| `@dataclass(frozen=True)` | Generates the constructor; settings cannot be changed after creation |
| `load_dotenv(ROOT / ".env")` | Copies `.env` lines into environment variables. A variable that already exists is not overwritten |
| `os.getenv("GEMINI_API_KEY", "")` | Empty string if missing. Phase 1 must fail with a clear message when it is empty |
| `os.getenv("GEMINI_MODEL") or "..."` | `or` also applies the default when the line exists but is blank |

This assumes the editable install above. A regular install would move the file and
`ROOT` would point to the wrong folder.

## The test

`monkeypatch.setenv` sets variables for one test and restores them afterwards. The
test checks two behaviours: a set variable beats the default, and a blank variable
falls back to the default.

## Secrets

`.gitignore` excludes `.env` and `.env.*`, then re-allows `.env.example` with `!`.
Put keys only in `.env`.
