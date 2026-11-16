# 9. Staff accounts, and a recorded consent before any voice data is kept

Date: 2026-11-16

## Status

Proposed. The consent notice text is a draft until the hospital's legal department approves it.

## Context

The app had no login: anyone who could reach it could read patients and cases, and the patient
access log ([ADR 0008](0008-patient-directory-by-pid.md)) could not say who looked a record up.
The team also proposes adapting speech recognition to each physician, which means keeping
recordings of their voice. A voice recording used to adapt to one person may be biometric data,
which is sensitive personal data.

Decree 13/2023/ND-CP no longer applies. Since 2026-01-01 the rules are the Personal Data
Protection Law 91/2025/QH15 and Decree 356/2025/ND-CP, which replaced it. What they ask of a
consent, and where this design answers it:

| Requirement | Source | Here |
| --- | --- | --- |
| Voluntary, and informed of the data, the purpose, the controller, and the subject's rights and obligations | Law, Art. 9(2) | The notice (`messages/consent.py`) has a section for each |
| One consent per purpose; no purpose tied to another | Law, Art. 9(4)(a)(b) | Two purposes, each with its own answer; the app works fully when both are declined |
| Silence is not consent; no default set to "agree" | Law, Art. 9(4)(d); Decree, Art. 6(3) | Nothing is pre-selected; the API refuses a decision that does not answer every purpose |
| The subject is told the data is sensitive | Decree, Art. 6(4) | Stated at the top of the notice, with the article |
| A form that can be printed or copied, and proof of who agreed, when, and to what | Law, Art. 9(3); Decree, Art. 6(1)(2) | `consent_records` and `consent_notices` (below) |
| Withdrawal at any time, not affecting earlier processing | Law, Art. 10 | `#/privacy`; a withdrawal is a new record |

Neither text names voice. The law defines biometric data as physical or biological traits that
are distinctive and stable and identify a person (Art. 31(2)); the decree lists biometric data as
sensitive (Art. 4(1)(đ)). Whether adaptation recordings fall under it is for legal to decide;
this design assumes they do.

## Decision

1. **Accounts are local.** `users` holds a username, the full name and a salted scrypt hash
   (`core/passwords.py`, standard library only). Passwords need 10 characters. Five failed
   sign-ins lock a username for 15 minutes (in memory, per process).
2. **The session is an HttpOnly cookie.** `v2t_session` holds a random token; `sessions` stores
   only its SHA-256 and an expiry (`V2T_AUTH_SESSION_HOURS`, 12). `SameSite=Strict` keeps it off
   cross-site requests, which is the CSRF protection; the browser also sends it with the
   dictation WebSocket handshake. `V2T_AUTH_COOKIE_SECURE=true` wherever the app is served
   over TLS.
3. **Every data endpoint needs a session**; only `/health`, `/version` and `/auth/*` do not.
   `V2T_AUTH_REQUIRED=false` is for tests and scripts.
4. **Sign-up needs the department code.** With `V2T_SIGNUP_CODE` set, a new account must give
   it. Without it, sign-up is open only when `V2T_ENV=dev` and closed everywhere else.
5. **Consent is its own screen, after sign-up.** Creating an account records nothing about
   consent. The next screen shows the notice and asks for an answer per purpose
   (`voice_profile`, `voice_model_training`). A user who has not answered the notice in force
   sees that screen before the app.
6. **The consent record is append-only.** Each decision is a row in `consent_records`: user,
   purpose, decision (`granted`, `declined`, `withdrawn`), UTC time, the hash of the notice, and
   the evidence (username and full name at that time, method, IP address, browser). The notice
   text itself is stored once per hash in `consent_notices`. Rows are never updated or deleted;
   the state of a purpose is its newest row, and it counts only for the notice in force.
7. **A voice profile belongs to one account and needs its owner's consent.** Voice profiles
   (per-physician ASR confusions, added to the dictation rules of the reports read with
   them) had a name but no owner: any caller could read or change any profile, or read a
   report with someone else's. Migration 0004 adds `voice_profiles.user_id`. A profile is
   visible and usable only by its owner (404 otherwise). Creating one, turning a variant on
   and dictating with it need the `voice_profile` purpose to be `granted` (403
   `VOICE_CONSENT_REQUIRED`); reading it and turning variants off do not, so a physician
   who withdrew can still see and clear what is kept.
8. **A changed notice asks again.** The hash covers the version, every sentence and the
   controller's name (`V2T_DATA_CONTROLLER`). Earlier decisions stay on record.

## Consequences

- No recording is stored yet; a voice profile holds text only (what ASR wrote, and the value
  meant). The enrollment reading and any feature that keeps audio must check the purpose the
  same way (`get_voice_profile_user` in `api/deps.py`) and belong to the signed-in user.
- Profiles created before migration 0004 have no owner and cannot be read through the API
  until `user_id` is set by hand. A draft already read with a profile keeps its recorded
  version after a withdrawal: the report must not change under the physician.
- A withdrawal is recorded at once, but removing data already kept (and retraining a shared
  model without it) has to be built with the feature that stores it. Decree 356, Art. 5 gives
  15 days to act on a withdrawal and 20 on a deletion request.
- Consent covers the physician's own voice only. Case audio also carries patient information;
  that needs its own legal basis.
- Still open: the patient access log and the report audit trail do not record the user id yet;
  there is no password reset, no administrator role and no idle timeout for shared workstations;
  the lockout is per process.
- Legal must confirm the notice text, the controller's legal name, the retention period, and
  whether a data protection impact assessment is needed before recordings are kept.
