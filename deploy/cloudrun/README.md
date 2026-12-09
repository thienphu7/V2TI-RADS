# Online demo on Google Cloud Run

A public trial of Voice2RADS for willing testers, at close to zero cost and with no GPU.
It is **not** the hospital deployment: that stays fully local (`docker-compose.yml`).

| Part | Demo | Hospital |
|---|---|---|
| Dictation (ASR) | "Đám mây" (default): ElevenLabs `scribe_v2_medical` API, **the audio leaves the server**; "Nhanh" Zipformer on CPU as fallback | Zipformer + PhoWhisper "Tối ưu" (GPU) |
| SLM | OpenAI API, `gpt-6-luna` (any OpenAI-compatible API works): **the transcript leaves the server** | Ollama on the hospital machine |
| Database | Neon free PostgreSQL | Local PostgreSQL |
| Consent notice | `cloud_demo` variant: says where the data goes | Hospital notice, unchanged |
| Data | Fictional patients only (banner in the UI) | Real patients |

Cloud Run scales to zero: with no visitors nothing runs. The first visit after a pause waits
for a cold start (about 20-40 s while the image starts and the model loads).

## 1. Accounts (once)

1. **Google Cloud**: a project with billing on (the free tier needs a billing account).
   Set a budget alert (Billing → Budgets, e.g. USD 5) so a mistake cannot run up a bill.
2. **Neon** (neon.tech, free plan): create a project in *AWS Asia Pacific (Singapore)*, next to
   the Cloud Run region. Copy the **direct** connection string (not the `-pooler` host: the
   migrations need a session connection) and change the scheme for SQLAlchemy:
   `postgresql+psycopg://USER:PASSWORD@ep-....ap-southeast-1.aws.neon.tech/neondb?sslmode=require`
3. **API keys**: the KPI benchmark (`eval/results/2026-12-08-kpi-benchmark.md`, ADR 0011)
   picked ElevenLabs `scribe_v2_medical` for speech and OpenAI `gpt-6-luna` for the findings.
   Create an OpenAI API key (platform.openai.com) and an ElevenLabs API key
   (elevenlabs.io → Developers → API keys, speech-to-text permission only). Check each
   provider's current data-use and retention terms for API traffic; the cloud consent notice
   says the audio goes to ElevenLabs and the transcript to OpenAI.
4. **gcloud CLI** signed in: `gcloud auth login`.

## 2. Secrets (once; update the same way)

In the Cloud Console → Security → Secret Manager → *Create secret*, paste each value
(no trailing newline):

| Secret | Value |
|---|---|
| `v2r-slm-api-key` | the OpenAI API key |
| `v2r-asr-cloud-api-key` | the ElevenLabs API key |
| `v2r-database-url` | the Neon URL from step 1 |
| `v2r-signup-code` | the registration code you give testers (new accounts need it) |

Never put these in `.env` files that are committed, in chat, or in the deploy script.

**Deployed before the rename to Voice2RADS (2026-12-09)?** The secrets were named `v2t-*`, the
service `v2t-demo` and the image repository `v2t`. Create the four `v2r-*` secrets with the same
values; the next deploy then makes a new service `v2r-demo` with a new URL. Pass
`-Service v2t-demo -Repo v2t` to keep the old service and its URL instead (the secrets must still
be the `v2r-*` ones). Delete the old service and secrets once nothing uses them.

## 3. Deploy

From the repository root:

```powershell
.\deploy\cloudrun\deploy.ps1 -Project YOUR_GCP_PROJECT -FeedbackUrl "https://forms.gle/..."
```

The script enables the APIs, builds the image on Cloud Build (no local Docker needed; target
`cloud-demo` of `docker/api.Dockerfile`), lets the service read the secrets and deploys. It
prints the service URL (`https://v2r-demo-....run.app`). Re-run it to ship a new version;
`-SlmModel` / `-SlmBaseUrl` / `-AsrCloudModel` switch the models without a code change.

Why these settings:

- `--max-instances 1`: sign-in throttling, the SLM queue and dictation sessions are kept in
  memory, so a second instance would split them.
- `--no-cpu-throttling`: the model preload and the SLM reading after a dictation run outside a
  request; with throttled CPU they would stall. Billing is then per instance lifetime.
- `--session-affinity`, `--timeout 3600`: dictation is a long WebSocket.
- `--min-instances 0`: nothing is billed while nobody uses it.

## 4. Cost

Check the current numbers on the pricing pages before relying on them (they change):

- Cloud Run: a monthly free allowance of vCPU-seconds and GiB-seconds. With 2 vCPU / 4 GiB this
  is roughly 30 instance-hours a month; an instance stays up about 15 minutes after the last
  request. A few test sessions a week stay inside it.
- Cloud Build: a free allowance of build minutes a month; one build takes ~10 minutes.
- Artifact Registry: 0.5 GB free; the image is larger (~1.5 GB), so a few cents a month.
  Delete old images now and then (Console → Artifact Registry → `v2r`).
- Neon free: one project, storage and compute hours enough for a trial; it suspends when idle
  (the first query after a pause takes a second).
- Speech and SLM APIs, paid per use (benchmark of 2026-12-08, list prices): about 250 ₫ per
  case at the 95th percentile, mostly ElevenLabs (US$0.25 an hour of audio with keyterms);
  `gpt-6-luna` costs about 14 ₫ a reading. Set a usage limit in both provider consoles.
  Either API failing is not fatal: the "Nhanh" engine decodes the dictation instead, and the
  rules fill the findings when the SLM fails.

## 5. Running the trial

- Testers open the URL, register with the code from step 2, read the cloud consent notice and
  try the fictional patients (or add their own fictional patient).
- Reset the cases between rounds: run `make reset-demo` locally with `V2R_DATABASE_URL` set to
  the Neon URL in your shell (not in a committed file). It empties patients, cases and their
  audit trail; accounts, voice profiles and consent records stay.
- Logs: Console → Cloud Run → `v2r-demo` → Logs. The API key is never logged.
- Stop the demo: `gcloud run services delete v2r-demo --region asia-southeast1`.
