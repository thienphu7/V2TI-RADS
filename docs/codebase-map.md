# Codebase map

Where to make a change. Paths under `app/` are in `backend/`.

## I want to change…

| Change | File | Then |
| --- | --- | --- |
| A TI-RADS field, value, phrase, point or threshold | `data/forms/tirads-acr-2017/ontology.yaml` | `make ontology`; commit the generated files; evaluate |
| What the LLM is told (TI-RADS) | `…/prompts/extraction/v<N>/system.template.md`, as a new version | `make ontology`; evaluate before and after |
| A Lung-RADS field, value, rule row or phrase | `data/forms/lungrads-<version>/ontology.yaml`, each version on its own | Physicians' review; `test_lungrads_*` |
| What the LLM is told (Lung-RADS) | `data/forms/lungrads-<version>/prompts/extraction/v<N>/`, as a new version; the one in use is `PROMPT_VERSION` in `services/rads/lungrads.py` | [ADR 0013](adr/0013-lungrads-extraction-contract.md); evaluate before and after ([`eval/lungrads`](../eval/lungrads/README.md)) |
| Which phrases the TI-RADS rules hear | `app/domain/tirads/dictation/lexicon.py`, `extraction.py` | Golden tests |
| When a denied finding is left empty | `app/domain/tirads/dictation/denial.py`; `app/domain/common/negation.py` with the normal values of each form (`app/domain/lungrads/negation.py`) | Evaluate |
| How rules and LLM are merged (TI-RADS) | `app/domain/tirads/dictation/slm_merge.py` | Evaluate |
| How a level or category is computed | `app/domain/tirads/scoring.py`; `app/domain/lungrads/table_2022.py`, `table_2026.py` (one version), `lesion.py`, `assess.py` (both) | Cite the source; [ADR 0015](adr/0015-two-lung-rads-versions-side-by-side.md) |
| A check or reminder | `app/domain/<system>/validation.py` or `checks.py`; shared ones in `domain/common/issues.py` | Text goes in `app/messages/` |
| Sentences of the report | `app/domain/<system>/render.py` | Golden files |
| Formatting of edited sections | `app/schemas/formatting.py`, `app/domain/common/formatting.py` | [ADR 0016](adr/0016-formatting-stored-as-data.md) |
| A built-in template | `data/forms/<form_id>/templates/` | |
| The printed header | `data/templates/report_header.json` | |
| Text the physician reads from the server | `app/messages/vi.py` (shared), `<system>.py`, `consent.py` | |
| Text or layout of a screen | `ui/src/views/`, `ui/src/workspace/` | `npm --prefix ui test` |
| How report lines look on screen, in print and in the history | `ui/src/report/` | Check all three: `npm --prefix ui run test:e2e -- formatting` |
| How one system looks on screen | `ui/src/rads/<system>/` | |
| An endpoint | `app/api/v1/`, model in `app/schemas/` | [api.md](api.md) |
| What a case does (signing, overrides, LLM answers) | `app/services/reports/` | |
| A speech engine | `app/adapters/asr/`, `app/services/asr_engines.py` | ASR benchmark |
| Words speech recognition listens for | `app/adapters/asr/biasing.py` (TI-RADS), `app/forms/keyterms.py` (the `say` phrases of every other pack) | ASR benchmark |
| Voice commands | `app/domain/common/commands.py` | |
| Where patients come from | `app/adapters/patients/`, interface in `services/interfaces.py` | [ADR 0008](adr/0008-patient-directory-by-pid.md) |
| The database | `app/adapters/storage/tables.py` and a new revision in `backend/migrations/` | [operations](operations.md#database) |
| A setting | `app/core/config.py` and `.env.example` | |
| A demo patient | `app/services/seed.py` | |

## Folders

| Folder | Holds |
| --- | --- |
| `backend/app/` | The application; layers in [architecture.md](architecture.md#layers) |
| `backend/migrations/` | Alembic revisions |
| `backend/tests/` | `unit/`, `integration/`, `contract/` (every RADS system), `golden/` (makers of the golden files), `e2e/` (server of the browser tests), `mutation/` (breaks the rules to test the tests, not in CI), `model/` (real models, not in CI), `fixtures/` |
| `data/forms/<form_id>/` | A form pack: everything one RADS system knows |
| `data/templates/` | Report headers |
| `ui/` | React and Vite; `src/rads/` is the registry of systems |
| `eval/` | Benchmarks; `results/` holds dated summaries that are not edited |
| `deploy/cloudrun/` | The online demo |
| `docker/`, `docker-compose*.yml` | Images and local services |
| `video/` | Source of the landing-page film; output in `ui/public/media/` |
| `scripts/` | Repository scripts outside the app |
| `notebooks/` | Experiments, never imported |

## Generated files

Do not edit these by hand:

| Files | Written by |
| --- | --- |
| `data/forms/tirads-acr-2017/schemas/`, `generated/`, `prompts/…/system.md`; `eval/slm/system_prompt.md` | `make ontology` |
| `ui/dist/` | `make ui-build` |
| `ui/public/media/` | `make video` |
| Contribution tables and `docs/contribution-data/` | `python scripts/generate_contributions.py` |
