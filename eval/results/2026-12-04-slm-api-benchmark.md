# SLM over an API for the online demo

Goal: pick a model for the online demo (`deploy/cloudrun`), which has no GPU and calls an
OpenAI-compatible API (`V2T_SLM_BACKEND=openai`) instead of Ollama. Same request as the app
(ontology prompt `onto1.0-30d177a7`, 3 few-shot turns, JSON schema, `temperature=0`; `seed=0`
except on Gemini, whose OpenAI endpoint refuses it), `clean` layer (157 test cases), scored
with `eval/slm/score.py`. Runs on 2026-12-04/05, free tiers only.

**Pick for the demo: `gemini-3.1-flash-lite`** (`deploy/cloudrun/deploy.ps1` default).

## Results

| Model | Provider | n | Cases OK | JSON valid | Nodule size | Physician TI-RADS | e2e TR | p50 latency |
|---|---|---|---|---|---|---|---|---|
| **`gemini-3.1-flash-lite`** | Gemini | 157 | **0.981** | 1.0 | 0.983 | 0.983 | 0.983 | 7.6 s |
| `gemini-3.5-flash-lite` (effort `low`) | Gemini | 157 | 0.968 | 1.0 | 0.974 | 0.974 | 0.974 | 10.5 s |
| `qwen3.5:4b` (baseline, Q4_K_M) | Ollama, local GPU | 157 | 0.834 | 1.0 | 0.897 | 0.974 | 0.936 | 51.5 s |
| `qwen/qwen3.8-27b` | Groq | 49 * | 0.776 | 0.796 | 0.982 | 0.982 | 0.982 | 43.2 s † |
| `openai/gpt-oss-20b` | Groq | 16 * | 0.625 | 1.0 | 0.824 | 1.0 | 1.0 | 66.8 s † |
| `gemini-3.8-flash` | Gemini | 9 * | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 171 s † |

\* incomplete run, not strictly comparable (`complete = False`).
† includes waits on rate limits (429) and overload (503).

- `gemini-3.1-flash-lite` fails 3 cases: SYN-024, SYN-121 (cysts) and SYN-169 (lymph node),
  all on which lobe a nodule is in. SYN-024 fails for every model: the dictation gives the left
  lobe size, then "1/3 giữa có nang" with no lobe, and its conclusion says right lobe. The
  dictation is ambiguous, not only the model.
- `gemini-3.5-flash-lite` fails 5 (SYN-024, -076, -121, -169, -172), the same kind of error,
  and is slower: no reason to prefer it.
- On the same 157 cases the local baseline fails 26, mostly nodule sizes (15).
- `gemini-3.8-flash` was stopped after 9 cases: about 3 minutes a case with repeated 429/503.

## Provider findings

**Groq free tier** (does not fit the demo):

- About 7,000-8,000 input tokens per minute per model, and `max_tokens` counts toward it: about
  one reading per minute. 200,000 tokens a day for `qwen3.8-27b`, about 36 readings a day
  shared by every tester.
- `qwen3.8-27b` answers about one case in five with misspelt keys (`isthus_thickness_mm`),
  sometimes a repeated token: Groq does not constrain this model's output to the schema.
  Strict mode (`json_schema.strict`, after dropping `uniqueItems`, which strict refuses) does
  not fix it: Groq checks after generation and answers HTTP 400 `json_validate_failed`. Not
  adopted.
- `gpt-oss-120b` is refused outright and `gpt-oss-20b` on longer cases (request larger than
  the per-minute limit). `qwen/qwen3-32b` and `llama-3.3-70b` are no longer offered.

**Gemini free tier:**

- The two flash-lite models ran the set in a day at 8 requests a minute without a rate limit.
- Gemini answers 503 ("model is experiencing high demand") now and then, for minutes at a time
  on `gemini-3.8-flash`. The app now waits 2 s and tries again (up to 2 retries); the benchmark
  waits 20 s.
- The OpenAI endpoint refuses `seed` (HTTP 400); `provider_options` drops it for Gemini.
  `gemini-3.5-flash-lite` refuses `reasoning_effort=none` (use `low`); model ids are listed as
  `models/<id>`.
- Data use: on the free tier Google may keep prompts and let human reviewers read them to
  improve its products; with a billing account on the project, use counts as paid and is not
  used that way (Gemini API Additional Terms). The cloud consent notice now says the provider
  may do this, and the demo only takes fictional data.

## Caveats

- One run per model at `temperature=0`; the 157 cases are synthetic, from one physician's
  style (see `eval/slm/README.md`).
- API models are not quantised and do not run on the hospital machine: this picks the demo's
  model only. The hospital deployment stays on Ollama.

Predictions: `eval/results/slm/predictions/*__api.jsonl` (gitignored).
