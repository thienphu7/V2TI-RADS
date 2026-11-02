# Voice2TI-RADS

Voice-to-structured thyroid ultrasound reporting: physician dictation (Vietnamese) → ASR → LLM feature extraction → ACR TI-RADS rule engine → structured report.

## Quick start

```bash
make setup        # install dependencies (uv) and pre-commit hooks
cp .env.example .env
make run          # API on http://localhost:8000 (docs at /docs)
make ui           # Streamlit UI on http://localhost:8501
```

The default `.env` uses fake ASR/LLM adapters, so the demo runs without a GPU.

## Repository layout

See [docs/CONVENTIONS.md](docs/CONVENTIONS.md) §2 for the full structure, layering rules and team conventions.

| Path | Purpose |
| --- | --- |
| `backend/app/` | FastAPI application |
| `ui/` | Streamlit front end (HTTP client only) |
| `data/schemas/` | Extraction/assessment JSON schemas and TI-RADS rules |
| `eval/` | Evaluation scripts and results |
| `docs/` | Conventions, API contract, ADRs |

## Contributing

Read [docs/CONVENTIONS.md](docs/CONVENTIONS.md) before opening a PR.
