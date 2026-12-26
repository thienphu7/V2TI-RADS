# Security and privacy

What the app keeps, what leaves the machine, and what must be settled before real patients. This
describes the software; it is not legal advice.

## What leaves the machine

Only what these two settings turn on:

| Setting | Sent | To |
| --- | --- | --- |
| Speech mode Tối ưu (`accurate`, with a key) | The audio of the dictation and a list of medical words | ElevenLabs |
| `V2R_SLM_BACKEND=openai` | The transcript, as text | The API in `V2R_SLM_BASE_URL` |

PID, name and date of birth are not part of either request, but **a physician may say them aloud**;
then they are in the audio and the transcript. The app does not remove them.

To keep everything local: `V2R_ASR_MODES=fast`, and `V2R_SLM_BACKEND=ollama` or `off`. Using the APIs
with real patients needs the hospital's agreement and terms that exclude training
([ADR 0011](adr/0011-cloud-asr-and-slm-sole-source.md)).

> [!WARNING]
> The `hospital` consent notice says that data is not moved outside the hospital. It is wrong when an
> API above is on. Until legal writes a text for that case, do not combine them.

## What is kept

| Data | Where | Note |
| --- | --- | --- |
| Patient identity, cases, transcripts, printed text | PostgreSQL | No automatic deletion; the retention period is an open decision |
| Who looked up which patient | `patient_access_log` | |
| What was changed in a case | `report_events` | |
| Accounts | `users`, `sessions` | Passwords as scrypt hashes, session tokens as SHA-256 |
| Consent decisions | `consent_records`, `consent_notices` | Added to, never changed |
| Voice profiles | `voice_profiles` | Words the ASR mishears per physician; needs their consent |
| Dictation audio | Not stored | In server memory while it is decoded, and up to 30 s after a lost connection. In the page's memory until its text is stored; never written to the disk by the app |

The database is not encrypted by the app: that is up to the server and its disks. Backups hold the
same data.

## Access

- Every data endpoint needs a signed-in account. `/health`, `/version`, `/deployment` and `/auth/*` do
  not. `V2R_AUTH_REQUIRED=false` is for tests.
- The session cookie is `HttpOnly` and `SameSite=Strict`. Behind HTTPS set `V2R_AUTH_COOKIE_SECURE=true`.
- Five failed sign-ins lock a user name for 15 minutes.
- **There are no roles.** Every account sees every case.
- The PID is sent in the request body, so it stays out of URLs and access logs.

## Secrets

- Keys live in `.env` or the platform's secret store. `.env` is ignored by git; `.env.example` holds
  placeholders. Keys are not logged.
- A key that was committed, pasted in a chat or put in a ticket is no longer secret: revoke it first,
  then clean up.
- Use a key with the least rights and a spending limit.

## The repository is public

- Never commit patient data, recordings, real names of patients, `.env` or a database dump. Test and
  demo patients are fictional.
- `eval/real/cases.jsonl.gpg` holds simulated cases, transcribed from a physician's own voice. It is
  encrypted; the key is a file outside git (`eval/real/crypt.py`).
- If something private was pushed, tell the repository's admin at once. Deleting the file does not
  remove it from the history or from copies.

## Before real patients

- [ ] Legal has approved the consent notice; [ADR 0009](adr/0009-accounts-and-voice-consent.md) is
  still "Proposed"
- [ ] The hospital has decided on the speech and LLM APIs
- [ ] Retention, backup and who may read the database are decided
- [ ] Roles, if the hospital wants them, exist
- [ ] The [deployment checklist](operations.md#deploying) is done
