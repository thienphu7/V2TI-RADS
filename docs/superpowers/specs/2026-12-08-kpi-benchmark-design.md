# End-to-end KPI benchmark: latency, cost per case, physician edit rate — design

Date: 2026-12-08. Status: approach C approved; candidate rules updated 2026-12-08, awaiting approval.

## Intent

The project board will approve further development only if one pipeline meets three targets
**at the same time, per case**:

| KPI | Target |
| --- | --- |
| Latency | < 25 s |
| Cost per case | < 500 ₫ |
| Physician edit rate | < 10 % (per field, see below) |

Cloud APIs are allowed for both ASR and SLM, and large models are in scope: the earlier "local,
small, fits a 4 GB GPU" limit no longer applies. **The model choice must come from measurements on
this project's data, not from reasoning about which model should be best.** The deliverable is a
table that shows every candidate pipeline against the three targets, a pick backed by that
table, and evidence from the running app for the pick.

## What exists today (2026-12-08)

- **SLM over an API** (`eval/results/2026-12-04-slm-api-benchmark.md`): `gemini-3.1-flash-lite`
  98.1 % cases OK on 157 clean scripts, p50 7.6 s (free tier). Local `qwen3.5:4b`: 83.4 %, 51.5 s.
  Larger models (`gemini-3.8-flash`, Groq models) were not completed: free-tier rate limits.
  Stored predictions record about 4.2 k prompt and 0.6 k output tokens per case.
- **ASR** (`2026-12-02-asr-vietnote.md`): only local engines measured. gipformer1.5 + hotwords
  WER 11.2 %; after the rules, 20 % of values omitted and 5 % wrong. No ASR API benchmarked.
- **Full stack** (`2026-11-19-fullstack-oracle.md`): ASR → LLM was only measured with local
  `qwen3.5:4b`: 13/44 cases without a critical error. Sizes are the main failure. ASR → API SLM
  never measured.
- **Latency** from "physician stops" to "draft ready" has never been measured; neither has cost.
- **In-app edit data exists**: `Override` keeps `value` and the `suggestion` it replaced
  (`backend/app/schemas/findings.py`), but no report aggregates it.

## Definitions

**Edit rate (per field), owner decision 2026-12-08.** For one case:

    edit rate = fields the physician must change / fields in the case's report

A field "must change" when the draft **omits** a value the gold has, gives a **wrong** value, or
gives a value the gold does not have (**invented**: unsupported value, phantom nodule field).
Denominator: the scored slots of the case as `eval/slm/score.py` defines them (gland slots plus,
for each gold nodule, `NODULE_SLOTS`), plus the slots of phantom nodules (they must be deleted).
The KPI is the **mean over cases**, reported with a 95 % bootstrap CI over cases; the board
target is met only if the **upper CI bound** is < 10 % (builder may also report the point
estimate). A field the draft leaves with an unresolved `alternative` (rules vs SLM disagree)
counts as an edit only if the value shown by default is wrong.

- Offline: draft vs gold, computed from `score_slots`/`score_case` counts.
- In the app: per finalized case, fields whose `Override.value` differs from `Override.suggestion`
  (including a suggestion of nothing) over the template's fields.

**Latency.** Wall-clock from the end of the last utterance (physician stops) to the draft the
physician reviews being complete, including the SLM answer. Streaming ASR that finishes during
dictation counts only for its tail after the stop. Report p50 and p95; target on **p95 < 25 s**
(p50 alone hides the 503/rate-limit tail seen on Gemini).

**Cost per case.** Paid-tier list price of every API call for one case (audio seconds or tokens,
input and output, incl. retries) plus the amortised compute of the server for that case. Prices
live in a dated config file with their source URL; ₫ uses a stated exchange rate. Free-tier runs
are measured but costed at paid prices. Target on the **mean and p95**.

## Approaches considered

- **A. Offline harness only.** Fast, compares many candidates on the same audio; latency misses
  the app's own network and queueing.
- **B. Through the deployed app only.** Most realistic latency/cost, but every candidate must be
  wired into the app first: slow.
- **C. A to select, B to confirm, plus in-app edit-rate report — chosen by the owner
  (2026-12-08).** Selection on comparable offline numbers; the board also sees the pick running in
  the app and a metric that keeps working on real cases during the pilot.

## Design

### Part 1 — offline end-to-end harness (`eval/e2e/`)

One runner, one pipeline per config entry (`eval/e2e/pipelines.json`):

    audio → ASR (local engine | ASR API | none) → app extraction (rules + SLM merge as in the app)
          → to_contract → score vs gold

plus a **single-call pipeline** type: a multimodal model that takes the audio and returns the
extraction JSON directly (same schema and ontology prompt as the SLM), with the app's rules run
on its transcript if it returns one, else on nothing.

- Reuse, do not fork: ASR runners from `eval/asr/` (`run.py`, `models.py`), SLM request from the
  app's adapters (`backend/app/adapters/slm/`, incl. the OpenAI-compatible backend), merge and
  scoring as `eval/asr/downstream.py` and `eval/slm/score.py` do. The SLM call must be the app's
  request (prompt version recorded) so results transfer to the app.
- Per case it records: transcript, raw answers, token / audio-second usage, every call's
  wall-clock, retries, errors. Cached per call (resume like `fullstack.py`).
- Latency is computed per case as the pipeline would run in the app (streaming ASR tail +
  sequential calls after stop), from measured call times; the harness states how it composes it.
- Output: `eval/results/<date>-kpi-benchmark.md` with one row per pipeline: edit rate (mean, CI),
  latency p50/p95, cost mean/p95, cases without a critical error, and a pass/fail mark per KPI;
  plus per-field breakdown of edits for the top pipelines.

**Data.**

- 44 synthetic recordings (`asr_bench`, `work-app-r2` cuts or raw audio for API/single-call
  pipelines), gold from `eval/slm/data/cases.jsonl`, **test split only** for the headline number.
- 16 manual-test recordings of 2026-12-02 with their local gold.
- `PHYS-001` (real physician) as a sanity row.
- Audio and gold that are local stay local; only fictional/synthetic audio goes to APIs.

**Candidates (owner decisions 2026-12-08).** Exact models and limits are checked against each
provider's official docs and price page at build time (not from memory or aggregator sites).

- **LLM (SLM step): OpenAI API only** — the owner's one paid key (`V2R_OPENAI_API_KEY`). Large
  models are in scope. Candidates come from the models the key lists (`/v1/models`); screen on the
  157 clean scripts with `eval/slm/run_benchmark.py --api https://api.openai.com/v1`, against the
  stored `gemini-3.1-flash-lite` and `qwen3.5:4b` rows as references. Single-call audio→JSON
  candidates are OpenAI models that accept audio, if the key lists any.
- **ASR, round 1: free API tiers first**, plus the two local engines as baselines
  (gipformer1.5 + hotwords, PhoWhisper-large + prompt). Leads found on 2026-12-08, all to verify
  for Vietnamese and current limits:

  | Provider | Free offer (lead) | Key variable |
  | --- | --- | --- |
  | Groq — `whisper-large-v3` / `-turbo` | free tier, limited by audio seconds per hour/day | `V2R_GROQ_API_KEY` |
  | ElevenLabs — Scribe | free plan, monthly credits | `V2R_ELEVENLABS_API_KEY` |
  | Deepgram — Nova-3 (Vietnamese added) | one-time sign-up credit | `V2R_DEEPGRAM_API_KEY` |
  | Azure AI Speech (F0) | 5 audio hours/month, real-time only | `V2R_AZURE_SPEECH_KEY`, `_REGION` |
  | Google Cloud Speech-to-Text | monthly free minutes | `V2R_GOOGLE_STT_CREDENTIALS`, `_PROJECT` |
  | Gemini API (audio input) | free tier; key already in `.env` (`V2R_GEMINI_API_KEY`) | existing |

  Use each provider's vocabulary/biasing feature with the app's hotword list where offered.
  A provider with no key in `.env` is skipped, not an error.
- **ASR, round 2 (only if round 1 misses a KPI):** paid ASR models (incl. OpenAI's transcription
  models on the existing key), after the owner tops up credits. Round 1's report says which KPI
  blocks and which providers are worth paying for.
- Free-tier audio budgets are small: the 60 recordings (~45 min) must fit each provider's free
  allowance; run screening on a subset if one does not, and say so in the report.
- Cost is always computed at the provider's **paid** price: a free tier does not carry a hospital's
  volume. Free-tier latency is reported but marked, since free queues may be slower than paid.

Run cheap screening first: SLM candidates on the 157 clean scripts (existing
`eval/slm/run_benchmark.py`), ASR candidates on WER/NumER/TermER (existing `eval/asr/score.py`).
Only the best few of each go into the full end-to-end grid. Prompt/hotword tuning per candidate
is allowed but must be done on the few-shot/dev split, never the test split.

**Selection rule.** Among pipelines whose KPIs all pass (upper bounds as above), pick the lowest
edit rate; ties → lower p95 latency, then lower cost. If none pass, report the frontier and which
KPI blocks each, with the per-field edits that dominate (expected: sizes), as input to the next
round of work.

### Part 2 — confirm in the app

- Wire the 1–2 best pipelines into the app behind config (existing `V2R_ASR_MODES`,
  `V2R_SLM_BACKEND`/model settings; new adapter only where an ASR API or single-call model needs
  one).
- Replay the same recordings through the deployed demo (`deploy/cloudrun`) with a script that
  calls the app's API, and record stop→draft time and the provider-billed cost. Report next to the
  offline numbers; flag any gap > 20 %.

### Part 3 — edit rate from the app

- A report (management command or admin API endpoint, builder's call) that computes the per-field
  edit rate for finalized cases from `Override` vs `suggestion`, per template and per pipeline
  (record which ASR/SLM produced the draft on the case if not already stored).
- No patient identifiers in the output; aggregate numbers only.

## Constraints

- The ontology YAML stays the single source of TI-RADS knowledge; prompts come from it.
- The hospital deployment is local today. Using an API there sends patient audio/transcripts out;
  that needs the hospital's agreement and a paid tier whose terms exclude training on the data.
  This benchmark uses only fictional/synthetic audio, so it does not depend on that agreement,
  but the report must state the data-flow consequence of the pick.
- Keys live only in the git-ignored `.env` (names listed in `.env.example`, section "KPI
  benchmark"); never printed, logged or written to results. Free tiers may keep and review data:
  only synthetic/fictional audio and text are sent.
- The OpenAI key is paid: set a spending cap on it before the full grid.
- Repo docs in English; reports to the PO outside the repo.

## Non-goals and anti-goals

- Not fine-tuning ASR in this work.
- Not changing extraction rules or the merge policy to win the benchmark; if the results point at
  rule or prompt changes, those are follow-up work measured with this harness.
- Anti-goal: a pick justified by a model's reputation or a single run on the free tier; a KPI
  number computed on the few-shot split; a latency that leaves out retries or the SLM wait.

## Left to the builder

- Exact provider list and versions (from current docs), retry/backoff values, concurrency.
- Harness file layout under `eval/e2e/`, cache format, CLI flags.
- How the single-call pipeline maps its answer into `to_contract`.
- Form of the in-app edit-rate report (command vs endpoint).

## Known limits

- Synthetic scripts from one physician's style, one reader for most audio: the board numbers are
  an estimate until the in-app edit rate is measured on real dictation in the pilot.
- n = 38–60 cases: report CIs; differences of a few points are noise.

## Addendum 2026-12-08 — app integration of the round-1 pick (owner-approved)

Round 1 (`eval/results/2026-12-08-kpi-benchmark.md`) picked ElevenLabs `scribe_v2_medical` +
keyterms with `gpt-6-luna`. Owner decisions for the app:

- **ASR mode `cloud`:** during dictation the app only records; at stop it sends the whole pass
  once to ElevenLabs (the configuration that was measured). The physician reads the filled
  report, not the transcript, so no live text is needed. Per-utterance calls are not used: not
  measured, and latency is not the bottleneck.
- The returned text is split into sentences (ElevenLabs word timestamps give each line its
  times) and stored as transcript segments, so evidence, history and the SLM work unchanged.
- **The LLM is the only source of the draft's values** (`gpt-6-luna` over the OpenAI API). The
  rule-based extraction is used only when the LLM fails (error) or is off; the draft then says
  so. While the LLM runs, the fields wait for it instead of showing rule values.
- **ASR API failure:** two retries; then the recorded audio is decoded by the local fast engine
  (gipformer) when it is installed, else an error is shown.
- Voice commands need per-utterance decoding and are off in `cloud` mode.
- PI-RADS / LUNG-RADS: on hold (owner, 2026-12-08).
