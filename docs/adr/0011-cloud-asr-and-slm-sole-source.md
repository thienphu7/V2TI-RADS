# 11. Dictation runs on a speech API and the SLM alone fills the draft

Date: 2026-12-08

## Status

Accepted (project owner, 2026-12-08). Adds the `cloud` ASR mode and makes the SLM the only
source of the draft's values. The local engines (Nhanh, Tối ưu) and the rule extraction stay, as
fallbacks.

## Context

The project board approves further work only if one pipeline meets three targets per case:
latency < 25 s, cost < 500 ₫ and a physician edit rate < 10 % per field. Speech and language APIs
are allowed. The model has to be chosen from benchmark results.

The end-to-end KPI benchmark (`eval/results/2026-12-08-kpi-benchmark.md`, 38 test cases) found:

| Pipeline | Edit rate (95 % CI) | Latency p95 | Cost p95 |
| --- | --- | --- | --- |
| ElevenLabs `scribe_v2_medical` + keyterms, then `gpt-6-luna` | **2.5 %** [1.2–4.2] | 16.1 s | 250 ₫ |
| gipformer1.5 (today's Nhanh), rules only | 14.8 % [11.0–19.1] | 0.6 s | 0 ₫ |

The ASR was measured on the whole recording, sent once after the stop. With the same transcripts
and SLM answers, "rules + SLM" and "SLM alone" differed by 0–0.7 points, inside every CI.

## Decision

1. **A `cloud` ASR mode** ("Đám mây"; since 2026-12-09 it is the `accurate` mode, see Amendment). It sends the whole dictation pass once, when the
   physician stops, to the ElevenLabs speech-to-text API. The request uses model
   `scribe_v2_medical`, language `vi`, and the app's TI-RADS hotwords as keyterms (at most 100).
   This is the configuration the benchmark measured. The answer's word timestamps cut the text
   into sentences at `.`, `?`, `!` and `;`, or at a pause of at least 1.5 s. Each sentence is
   stored as one transcript segment, so evidence, history and the SLM run are unchanged.
   - **No live text.** The physician sees no words while dictating; the report fields fill once
     the SLM answers.
   - **Voice commands are off** in this mode: a command only makes sense while the text arrives
     live.
   - **Pausing** stops sending audio but does not send the pass. "Kết thúc đọc" (or a closed
     socket) sends it.
2. **Failure handling.** A failed call (transport error, 408, 429, 5xx) is retried twice. If it
   still fails, the loaded local engine (Nhanh) decodes the same audio. Without a local engine,
   the physician gets one error (`ASR_CLOUD_FAILED`) and the case is unchanged.
3. **The SLM is the only source of values** (`V2R_SLM_SOLE_SOURCE=true`, the default). With its
   answer ready, every value on the draft is the SLM's, including margin, shape and echogenic
   foci, which the earlier merge took from the rules. The rules still run, but only to:
   - pair nodules, so a physician's value stays on its nodule across readings;
   - give the quoted words as evidence when they read the same value.

   The SLM contract holds every field of the TI-RADS form (extraction schema 1.3, 2026-12-09):
   lobe and nodule volumes, swallowing, the nodule's relation ("sát bao giáp", which FNA rule
   F02 reads), unspecified calcification, the comparison with the last exam and the post-op
   fields. Schema 1.2 had no place for them, so in this mode they stayed empty and F02 never
   fired; a stored 1.2 answer still loads, with those fields empty.

   While the SLM is queued or running, the draft keeps its last SLM answer (none before the
   first). If the SLM is off or failed, the rules fill the draft as before: they are the
   fallback. `false` restores the earlier merge, where the rules fill the SLM's gaps.
4. **The deployed demo** offers `cloud,fast`, defaulting to `cloud`. It uses OpenAI `gpt-6-luna`
   with reasoning effort `low`. The keys are the secrets `v2r-asr-cloud-api-key` and
   `v2r-slm-api-key`, and they are never logged. The cloud consent notice says that the audio
   goes to ElevenLabs and the transcript to OpenAI.
5. **ACR scoring is unchanged.** Points, TR level and FNA advice stay deterministic and come from
   the ontology.
6. **PI-RADS and LUNG-RADS** are on hold. When they are built, they will be API-only (ASR + LLM)
   with no rule extraction.

## Consequences

- **The audio and the transcript leave the machine.** A hospital deployment needs the hospital's
  agreement and paid API terms that exclude training. Until then, the hospital configuration
  keeps the local mode (`V2R_ASR_MODES=fast`).
- **About 250 ₫ per case** at list prices (p95), mostly the speech API.
- **Waiting after "Kết thúc đọc":** about 16 s at p95 for the API ASR and the SLM together. The
  UI shows "Đang chuyển giọng nói…" and waits up to 90 s.
- **The evidence is synthetic dictation by one reader.** The in-app edit rate
  (`manage.py edit-rate`, from the physicians' changes) must confirm it on real dictation.

## Amendment 2026-12-09: the API pipeline is "Tối ưu"

At the owner's request the UI offers two modes, not three. `accurate` ("Tối ưu") is now the
ElevenLabs + SLM pipeline above, and the `cloud` mode is gone; PhoWhisper is no longer an app
engine (its adapter and `V2R_ASR_PHOWHISPER_*` settings are removed; it stays in the ASR
benchmark). `fast` ("Nhanh", Zipformer) is unchanged and still decodes a pass the API could not.
An older `.env` that still names `cloud` in `V2R_ASR_MODES` or `V2R_ASR_DEFAULT_ENGINE` is read as
`accurate`. The hospital configuration that must keep audio on the machine sets
`V2R_ASR_MODES=fast`.

## Amendment 2026-12-26: a denied finding is left empty

Project owner, 2026-12-26. The LLM can turn a negation around ("không có vi vôi hóa" read as punctate foci).
A value the dictation denies is left out of the draft and a reminder (`DENIED_FINDING`) quotes the denial. The
TI-RADS prompt asks for no quote, so the words come from the rules: what they quote for the foci of the same
nodule, or a denied capsule break or vertical shape that is said nowhere else
(`domain/tirads/dictation/denial.py`). The rules can therefore take a value away; they still never supply one.
The nodule then lacks a feature, so its level is usually provisional until the physician fills it.
