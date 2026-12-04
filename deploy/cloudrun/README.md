# Online demo on Google Cloud Run

A public trial of Voice2TI-RADS for willing testers, at close to zero cost and with no GPU.
It is **not** the hospital deployment: that stays fully local (`docker-compose.yml`).

| Part | Demo | Hospital |
|---|---|---|
| Dictation (ASR) | Zipformer "Nhanh" on CPU, inside the container | Zipformer + PhoWhisper "Tối ưu" (GPU) |
| SLM | OpenAI-compatible API (Groq, Gemini, ...): **the transcript leaves the server** | Ollama on the hospital machine |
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
3. **SLM API key**: the benchmark picked `gemini-3.1-flash-lite`
   (`eval/results/2026-12-04-slm-api-benchmark.md`), so create a Gemini API key in Google AI
   Studio (aistudio.google.com/apikey) **inside the same GCP project**. On the free tier Google
   may keep prompts and let its reviewers read them to improve its products; once the project
   has a billing account, Gemini use counts as paid for data use and is not used that way (check
   the current Gemini API Additional Terms). The cloud consent notice says this either way.
4. **gcloud CLI** signed in: `gcloud auth login`.

## 2. Secrets (once; update the same way)

In the Cloud Console → Security → Secret Manager → *Create secret*, paste each value
(no trailing newline):

| Secret | Value |
|---|---|
| `v2t-slm-api-key` | the SLM API key |
| `v2t-database-url` | the Neon URL from step 1 |
| `v2t-signup-code` | the registration code you give testers (new accounts need it) |

Never put these in `.env` files that are committed, in chat, or in the deploy script.

## 3. Deploy

From the repository root:

```powershell
.\deploy\cloudrun\deploy.ps1 -Project YOUR_GCP_PROJECT -FeedbackUrl "https://forms.gle/..."
```

The script enables the APIs, builds the image on Cloud Build (no local Docker needed; target
`cloud-demo` of `docker/api.Dockerfile`), lets the service read the secrets and deploys. It
prints the service URL (`https://v2t-demo-....run.app`). Re-run it to ship a new version;
`-SlmModel` / `-SlmBaseUrl` switch the model without a code change.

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
  Delete old images now and then (Console → Artifact Registry → `v2t`).
- Neon free: one project, storage and compute hours enough for a trial; it suspends when idle
  (the first query after a pause takes a second).
- SLM API: free tiers have per-minute and per-day limits; one reading is one request of about
  5K tokens (an edit of the transcript is a new reading). The Groq free tier allowed only about
  36 readings a day; Gemini flash-lite ran the 157-case benchmark in a day without hitting its
  limit. Gemini sometimes answers 503 ("high demand"); the app tries again after 2 s.

## 5. Running the trial

- Testers open the URL, register with the code from step 2, read the cloud consent notice and
  try the fictional patients (or add their own fictional patient).
- Reset the cases between rounds: run `make reset-demo` locally with `V2T_DATABASE_URL` set to
  the Neon URL in your shell (not in a committed file). It empties patients, cases and their
  audit trail; accounts, voice profiles and consent records stay.
- Logs: Console → Cloud Run → `v2t-demo` → Logs. The API key is never logged.
- Stop the demo: `gcloud run services delete v2t-demo --region asia-southeast1`.
