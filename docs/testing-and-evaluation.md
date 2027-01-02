# Testing and evaluation

Tests say the code does what was decided. Evaluation says how well a model or rule reads dictation.

## Tests

```bash
make check                    # generated files, ruff, mypy, pytest
npm --prefix ui test
npm --prefix ui run build
npm --prefix ui run test:e2e  # after the build; needs Chrome
```

CI runs these on every pull request, with PostgreSQL. No test needs a GPU, a key or a network.

| Suite | In | Proves |
| --- | --- | --- |
| Unit | `backend/tests/unit/` | Scoring, extraction, checks, report text |
| Integration | `backend/tests/integration/` | The API with fake speech and LLM |
| Contract | `backend/tests/contract/` | Every registered RADS system takes a case from dictation to signing; a made-up one shows that adding a system edits no shared code |
| Boundaries | `unit/test_boundaries.py`, `ui/src/rads/index.test.js` | No import across systems or layers; shared code names no system |
| Golden | `unit/golden/`, `unit/domain/test_lungrads_report.py` | Output is byte for byte what it was |
| Stored reports | `unit/services/test_stored_reports.py` | Reports saved by older versions still load |
| Messages | `unit/test_messages_location.py` | Physician-facing text is in `app/messages/` |
| Generated cases | `unit/domain/**/test_*_properties.py` | Every TI-RADS combination, each size step of Lung-RADS v2022, denials in every wording, spoken numbers |
| UI | `ui/src/**/*.test.js` | Logic of the screens; no browser |
| Browser | [`ui/e2e/`](../ui/e2e/README.md) | The real UI and API from dictation to print, a second screen, a lost connection, keyboard and WCAG rules, the look of each screen |
| Real model | `backend/tests/model/`, `pytest -m model` | Not in CI; needs `V2R_TEST_AUDIO` |

Storage tests use SQLite unless `V2R_TEST_DATABASE_URL` names a PostgreSQL; ten tests are skipped
without it. They use a schema of their own and leave the data alone.

### Golden files

A red golden test means the output changed. If you did not intend it, fix the code. If you did, the
new file is a clinical change: review the diff with a physician and explain it in the pull request.

### Do the tests notice a broken rule?

`python backend/tests/mutation/run.py [target ...]` makes one small change at a time in the scoring and
reading rules and lists those no test fails on. Run it after changing a rule. It takes minutes and is
not in CI. Some changes on its list alter nothing that can happen; read them before writing a test.

### By hand

[three-templates.md](manual-tests/three-templates.md) has dictation scripts with expected results.
Not covered by any automatic test: a real microphone, the paper that leaves the printer.

## Evaluation

| Question | Tool | Data |
| --- | --- | --- |
| Which LLM reads best? | [`eval/slm`](../eval/slm/README.md): `make bench-check`, `make bench`, `make bench-score` | 180 synthetic TI-RADS dictations |
| How well does the LLM read Lung-RADS? | [`eval/lungrads`](../eval/lungrads/README.md); costs money, capped | 120 synthetic dictations, text only |
| How well does the LLM read a form made from a pack? | [`eval/packs`](../eval/packs/README.md): checks the cases, scores recorded answers; calls no model | 30 synthetic cases each for PI-RADS, O-RADS and LI-RADS, 15 for each BI-RADS form; not read by a physician, no model measured |
| Which speech model? | [`eval/asr`](../eval/asr/README.md) | Recordings of synthetic scripts, not in the repository |
| Edit rate, latency, cost of the whole pipeline | `eval/e2e/run_e2e.py`; needs API keys and costs money | 38 recorded test cases |
| Does a rule change help on physicians' dictation? | `eval/real/check.py` | Simulated cases read by a physician, encrypted; the key is outside git |
| How much do physicians change in use? | `python -m app.manage edit-rate` | Signed cases in the database |

Targets set by the board: under 25 s, under 500 ₫ and under 10 % edits per field
([ADR 0011](adr/0011-cloud-asr-and-slm-sole-source.md)). The chosen pipeline reached them on synthetic
dictation by one reader. It has not been measured on real dictation. Lung-RADS is measured on written
text only: no speech, and no physician's dictation.

Rules for a result:

- Change one thing; compare before and after on the same cases.
- Give the number of cases and an interval, not only a percentage.
- An LLM can answer the same request differently, even at temperature 0. Repeat runs before
  concluding from one case.
- Write a dated file in `eval/results/`; do not edit an old one.
