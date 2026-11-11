# 6. PostgreSQL with Alembic migrations instead of a local SQLite file

Date: 2026-11-11

## Status

Accepted.

## Context

Patients, report cases, their audit trail and custom templates were stored in one SQLite file
(`data/local/voice2tirads.sqlite3`) whose tables were created by the app at start-up. That was
enough for the MVP demo on one machine, but not for production use in the department:

- several workstations and the API process must share one database safely, with backups,
  point-in-time recovery and access control, which a file inside a container volume does not give;
- the schema changed silently on start-up (`CREATE TABLE IF NOT EXISTS`), with no history and no
  way to evolve a column without hand-written SQL;
- the team had no tool to look at the data except the app itself.

## Decision

1. **PostgreSQL is the database of every deployment.** The URL is `V2T_DATABASE_URL`
   (`postgresql+psycopg://...`). Locally and in the demo, Docker Compose runs it as the
   `postgres` service: pinned image (`postgres:18.6`), named volume `pgdata`, a `pg_isready`
   health check that the API waits for, and the port published on `127.0.0.1` only. Production
   points the same variable at a managed or dedicated PostgreSQL; the compose service is not a
   production database server.
2. **SQLAlchemy Core with psycopg 3**, not an ORM. The store keeps its shape (`ReportStore`):
   each case is one JSON document plus the columns that are queried or sorted on. Core is a thin
   layer over the existing SQL and keeps the queries portable. Documents use PostgreSQL `json`,
   not `jsonb`, because `jsonb` reorders keys and template phrases and overrides are shown in
   insertion order; a later migration can switch a column to `jsonb` when it needs an index.
3. **Alembic owns the schema.** Revisions live in `backend/migrations/`; `make migrate` (and the
   API image, before uvicorn starts) applies them. The app never creates tables and refuses to
   start when the database is not at the latest revision.
4. **Demo data stays.** `V2T_SEED_DEMO` seeds the mock patients and demo cases into an empty
   database on start-up, as before. `make reset-demo` empties the tables and reseeds them
   directly, so the running app needs no restart.
5. **pgAdmin 4 for development only.** `dpage/pgadmin4` (pinned) runs under the compose profile
   `tools` (`make pgadmin`), on `127.0.0.1:5050`, with the database pre-registered in
   `docker/pgadmin/servers.json`. `make up` never starts it, and production does not ship it.
6. **Tests.** Unit and API tests keep running on in-memory SQLite, built by the same Alembic
   migrations, so they stay fast and need no Docker. `tests/integration/test_storage.py` runs the
   store, the migrations (including a check that they match `tables.py`) and `reset-demo` on
   both SQLite and PostgreSQL; the PostgreSQL runs need `V2T_TEST_DATABASE_URL`, which CI sets
   with a `postgres` service container. Each run uses a throwaway schema, so pointing it at the
   development database is safe. We chose this over a PostgreSQL container for every test
   because the store is the only code that touches SQL, and the contract tests cover it on
   both engines.

## Consequences

- Docker starts a fourth container and needs `POSTGRES_PASSWORD` (and `PGADMIN_PASSWORD` for
  pgAdmin) in `.env`; compose refuses to start without them. Passwords must be URL-safe because
  the API's URL is built from them.
- The new dependencies (SQLAlchemy, psycopg, Alembic) change `uv.lock`, so the next image build
  reruns the `uv sync` layer.
- Cases in the old SQLite file (`appdata` volume or `data/local/`) are not migrated: they are
  demo data and are reseeded. The `appdata` volume is no longer used and can be removed with
  `docker volume rm` once nothing in it is needed.
- Every schema change is a reviewed migration; a merged migration is never edited.
- SQL that only works on PostgreSQL must stay out of the store, or the SQLite unit tests need a
  PostgreSQL-only marker. Revisit decision 6 if that becomes common.
- Backups, retention and access control of the production database are the operator's job and
  are not covered here.
