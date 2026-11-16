# 8. New cases start from the patient's PID, through a patient directory

Date: 2026-11-12

## Status

Accepted. Changes the demo data of [ADR 0006](0006-postgresql-database.md), decision 4.

## Context

The new-case dialog offered a drop-down of six mock patients, each with a seeded open case that
showed one scenario. That was enough for the MVP demo, but not for use in the department:

- at the workstation, the physician knows the patient's PID (from the order or the patient's
  card), not a list position; picking a name from a list invites choosing the wrong patient;
- name, gender and date of birth must come from one place, the hospital system (HIS), not be
  typed again for each study;
- the HIS is not connected yet, so testers still need patients to work with, including the two
  who have an earlier study for the history panel;
- personal data is read in this flow, so who opened which record has to be traceable.

## Decision

1. **The physician types a PID; the record comes from a patient directory.** `PatientDirectory`
   (`services/interfaces.py`) finds a patient by PID and, where allowed, lists or registers
   patients. The dialog shows the record found (name, gender, date of birth and age, number of
   earlier studies) and creates the case only for a patient that was found.
2. **One adapter for now: `local`** (`adapters/patients/local.py`), backed by the `patients`
   table. `V2T_PATIENT_SOURCE` picks the adapter; any other value stops the app at start-up, so
   a misconfigured deployment never runs on the wrong patients. An HIS adapter is a new class
   with the same interface and is read-only (`can_list` and `can_register` false).
3. **Registration is a switch.** With the local source and `V2T_PATIENT_REGISTRATION=true`, an
   unknown PID can be registered from the dialog (name, gender, date of birth, validated by the
   API). Production turns it off; the API then answers 403 `PATIENT_REGISTRATION_DISABLED`.
4. **The PID is a column, unique and indexed.** Migration 0002 adds `patients.pid` (filled from
   the stored records) with a unique constraint and `patients.created_at`. Registering a PID
   that already exists is 409 `PATIENT_EXISTS`.
5. **The PID stays out of URLs and logs.** Lookup is `POST /patients/lookup {pid}`, so the PID
   is not in access logs or browser history, and a 404 does not repeat it. Every lookup and
   registration is written to `patient_access_log` (time, action, patient id, or none when no
   patient was found).
6. **Demo data is a registry.** `V2T_SEED_DEMO` adds 20 fictional patients (PIDs 24010501 to
   24010520) whenever they are missing, and, on an empty database, one earlier printed study
   each for Nguyễn Thị Lan (24010501) and Lê Thị Hoa (24010503). The open scenario cases are
   no longer seeded; testers create cases through the dialog.

## Consequences

- An existing database keeps its old demo cases until `make reset-demo`; the registry patients
  are added at the next start.
- The access log has no user yet. Sign-in now exists
  ([ADR 0009](0009-accounts-and-voice-consent.md)); adding the user id to the log is still open.
- The scenario cases (misrecognition, missing information, override) are no longer one click
  away; the extraction tests cover them, and testers dictate them in a new case.
- Connecting the HIS needs its interface (API, HL7 or a database view) and a new adapter; the
  UI and the case flow do not change.
