"""SQL persistence for patients, report cases, their audit trail and custom templates.

PostgreSQL in every deployment (ADR 0006); the queries are SQLAlchemy Core and stay portable, so
unit tests run on in-memory SQLite. The schema is owned by the Alembic migrations, not by this
class: run `make migrate` (Docker does it before the API starts).
"""

import json
import threading
from collections.abc import Iterator, Mapping, Sequence
from contextlib import AbstractContextManager, contextmanager, nullcontext
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Engine, Table, create_engine, delete, event, func, insert, select, update
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.engine import Connection
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import StaticPool

from app.adapters.storage.tables import (
    consent_notices,
    consent_records,
    patient_access_log,
    patients,
    report_events,
    reports,
    sessions,
    templates,
    users,
    voice_profile_versions,
    voice_profiles,
)
from app.core.errors import PatientExistsError, ReportChangedError, UsernameTakenError
from app.schemas.auth import ConsentNotice, ConsentRecordRead, ConsentStatus, StoredUser
from app.schemas.reports import NewEvent, Patient, ReportEvent, StoredReport
from app.schemas.templates import ReportTemplate
from app.schemas.voice_profiles import VoiceProfileRead, VoiceProfileVersion


def build_engine(url: str) -> Engine:
    """Engine for a database URL; `sqlite://` (in memory) shares one connection across threads."""
    if not url:
        raise ValueError("V2R_DATABASE_URL is not set (see .env.example)")
    if url.startswith("sqlite"):
        memory = url in ("sqlite://", "sqlite:///:memory:")
        engine = create_engine(
            url,
            connect_args={"check_same_thread": False},
            **({"poolclass": StaticPool} if memory else {}),
        )
        event.listen(engine, "connect", _sqlite_foreign_keys)
        return engine
    # pre_ping drops connections the database closed (restart, idle timeout) before use
    # connect_timeout: an unreachable host fails within seconds instead of hanging (on Windows
    # "localhost" tries ::1 first, while Docker publishes the port on 127.0.0.1 only)
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
        connect_args={"connect_timeout": 10},
    )


def _sqlite_foreign_keys(dbapi_connection: Any, _record: Any) -> None:
    """SQLite checks foreign keys only when asked, per connection (PostgreSQL always does)."""
    dbapi_connection.execute("PRAGMA foreign_keys = ON")


def _aware(value: datetime) -> datetime:
    """SQLite returns naive datetimes; every stored time is UTC."""
    return value if value.tzinfo else value.replace(tzinfo=UTC)


class SqlStore:
    """Store over a SQLAlchemy engine; each operation runs in its own short transaction."""

    def __init__(self, engine: Engine) -> None:
        """Use an engine whose database is already migrated."""
        self._engine = engine
        # SQLite (tests) shares one connection between threads, so operations take turns;
        # PostgreSQL gives each operation its own pooled connection
        self._lock: AbstractContextManager[Any] = (
            threading.RLock() if engine.dialect.name == "sqlite" else nullcontext()
        )

    @contextmanager
    def _read(self) -> Iterator[Connection]:
        with self._lock, self._engine.connect() as conn:
            yield conn

    @contextmanager
    def _write(self) -> Iterator[Connection]:
        with self._lock, self._engine.begin() as conn:
            yield conn

    @classmethod
    def from_url(cls, url: str) -> "SqlStore":
        """Store for a database URL (see build_engine)."""
        return cls(build_engine(url))

    @property
    def engine(self) -> Engine:
        """The underlying engine (health checks, migrations in tests)."""
        return self._engine

    def close(self) -> None:
        """Close all pooled connections."""
        self._engine.dispose()

    def ping(self) -> None:
        """Raise if the database cannot be reached."""
        with self._read() as conn:
            conn.execute(select(1))

    def _upsert(self, conn: Connection, table: Table, row: Mapping[str, Any]) -> None:
        """Insert a row, or update every column of the row with the same primary key."""
        dialect = conn.dialect.name
        if dialect == "postgresql":
            stmt: Any = postgresql.insert(table).values(**row)
        elif dialect == "sqlite":
            stmt = sqlite.insert(table).values(**row)
        else:  # pragma: no cover - only PostgreSQL and SQLite are supported
            raise NotImplementedError(f"upsert on {dialect}")
        keys = [c.name for c in table.primary_key.columns]
        updates = {k: stmt.excluded[k] for k in row if k not in keys}
        conn.execute(stmt.on_conflict_do_update(index_elements=keys, set_=updates))

    # -- patients --------------------------------------------------------------
    def save_patient(self, patient: Patient) -> None:
        """Insert or replace a patient; raise PatientExistsError when another one has its PID."""
        row = {"id": patient.id, "pid": patient.pid, "body": patient.model_dump(mode="json")}
        with self._write() as conn:
            other = conn.execute(
                select(patients.c.id).where(patients.c.pid == patient.pid)
            ).scalar_one_or_none()
            if other is not None and other != patient.id:
                raise PatientExistsError(f"PID {patient.pid} belongs to another patient")
            created = conn.execute(
                select(patients.c.created_at).where(patients.c.id == patient.id)
            ).scalar_one_or_none()
            self._upsert(conn, patients, {**row, "created_at": created or datetime.now(UTC)})

    def get_patient_by_pid(self, pid: int) -> Patient | None:
        """The patient with this hospital PID, or None."""
        with self._read() as conn:
            body = conn.execute(
                select(patients.c.body).where(patients.c.pid == pid)
            ).scalar_one_or_none()
        return Patient.model_validate(body) if body is not None else None

    def log_patient_access(self, action: str, patient_id: str | None) -> None:
        """Record a lookup or registration (patient_id None = lookup found nothing)."""
        with self._write() as conn:
            conn.execute(
                insert(patient_access_log).values(
                    at=datetime.now(UTC), action=action, patient_id=patient_id
                )
            )

    def list_patient_access(self, patient_id: str | None = None) -> list[tuple[str, str | None]]:
        """(action, patient_id) of the access log, oldest first; for tests and audits."""
        log = patient_access_log.c
        query = select(log.action, log.patient_id).order_by(log.id)
        if patient_id is not None:
            query = query.where(log.patient_id == patient_id)
        with self._read() as conn:
            return [(r.action, r.patient_id) for r in conn.execute(query)]

    def list_patients(self) -> list[Patient]:
        """All patients by name."""
        with self._read() as conn:
            rows = conn.execute(select(patients.c.body)).scalars().all()
        return sorted((Patient.model_validate(r) for r in rows), key=lambda p: p.full_name)

    def get_patient(self, patient_id: str) -> Patient | None:
        """One patient or None."""
        with self._read() as conn:
            body = conn.execute(
                select(patients.c.body).where(patients.c.id == patient_id)
            ).scalar_one_or_none()
        return Patient.model_validate(body) if body is not None else None

    # -- reports ---------------------------------------------------------------
    def save_report(self, report: StoredReport, events: Sequence[NewEvent] = ()) -> None:
        """Insert or replace a case and add its audit entries, in one transaction.

        The stored row is locked while its version is compared, so of two saves made on the same
        copy only the first is kept; the other raises ReportChangedError.
        """
        saved = report.model_copy(update={"version": report.version + 1})
        row = {
            "id": saved.id,
            "patient_id": saved.patient_id,
            "status": saved.status.value,
            "updated_at": saved.updated_at,
            "body": saved.model_dump(mode="json"),
        }
        with self._write() as conn:
            stored = conn.execute(
                select(reports.c.body).where(reports.c.id == report.id).with_for_update()
            ).scalar_one_or_none()
            if stored is None:
                conn.execute(insert(reports).values(**row))
            elif stored.get("version", 0) != report.version:
                raise ReportChangedError(
                    "The report was changed elsewhere", {"version": stored.get("version", 0)}
                )
            else:
                conn.execute(update(reports).where(reports.c.id == report.id).values(**row))
            for entry in events:
                self._insert_event(conn, report.id, entry)
        report.version = saved.version

    def get_report(self, report_id: str) -> StoredReport | None:
        """One case or None."""
        with self._read() as conn:
            body = conn.execute(
                select(reports.c.body).where(reports.c.id == report_id)
            ).scalar_one_or_none()
        return StoredReport.model_validate(body) if body is not None else None

    def list_reports(self) -> list[StoredReport]:
        """All cases, most recently updated first."""
        with self._read() as conn:
            rows = conn.execute(
                select(reports.c.body).order_by(reports.c.updated_at.desc())
            ).scalars()
            return [StoredReport.model_validate(r) for r in rows]

    def count_reports(self) -> int:
        """Number of stored cases."""
        with self._read() as conn:
            return int(conn.execute(select(func.count()).select_from(reports)).scalar_one())

    # -- audit trail -----------------------------------------------------------
    def add_event(
        self, report_id: str, kind: str, summary: str, payload: dict[str, object] | None = None
    ) -> None:
        """Append an audit entry that comes with no change of the case."""
        with self._write() as conn:
            entry = NewEvent(kind=kind, summary=summary, payload=payload)
            self._insert_event(conn, report_id, entry)

    @staticmethod
    def _insert_event(conn: Connection, report_id: str, entry: NewEvent) -> None:
        # dates, enums and other values the payload may hold are stored as their text
        body = json.loads(json.dumps(entry.payload or {}, ensure_ascii=False, default=str))
        conn.execute(
            insert(report_events).values(
                report_id=report_id,
                at=datetime.now(UTC),
                kind=entry.kind,
                summary=entry.summary,
                payload=body,
            )
        )

    def list_events(self, report_id: str) -> list[ReportEvent]:
        """Audit trail of a case, newest first."""
        e = report_events.c
        with self._read() as conn:
            rows = conn.execute(
                select(e.id, e.at, e.kind, e.summary)
                .where(e.report_id == report_id)
                .order_by(e.id.desc())
            ).all()
        return [ReportEvent(id=r.id, at=_aware(r.at), kind=r.kind, summary=r.summary) for r in rows]

    # -- custom templates ------------------------------------------------------
    def save_template(self, template: ReportTemplate) -> None:
        """Insert or replace a custom template."""
        with self._write() as conn:
            body = template.model_dump(mode="json")
            self._upsert(conn, templates, {"id": template.id, "body": body})

    def list_templates(self) -> list[ReportTemplate]:
        """Custom templates."""
        with self._read() as conn:
            rows = conn.execute(select(templates.c.body).order_by(templates.c.id)).scalars()
            return [ReportTemplate.model_validate(r) for r in rows]

    def delete_template(self, template_id: str) -> None:
        """Remove a custom template."""
        with self._write() as conn:
            conn.execute(delete(templates).where(templates.c.id == template_id))

    # -- accounts and sessions (ADR 0009) ----------------------------------------
    def create_user(self, user: StoredUser) -> None:
        """Insert an account; raise UsernameTakenError when the username is in use."""
        with self._write() as conn:
            taken = conn.execute(
                select(users.c.id).where(users.c.username == user.username)
            ).scalar_one_or_none()
            if taken is not None:
                raise UsernameTakenError("This username is already in use")
            conn.execute(insert(users).values(**user.model_dump()))

    def _user(self, where: Any) -> StoredUser | None:
        with self._read() as conn:
            row = conn.execute(select(users).where(where)).one_or_none()
        if row is None:
            return None
        return StoredUser(**{**row._asdict(), "created_at": _aware(row.created_at)})

    def get_user_by_username(self, username: str) -> StoredUser | None:
        """The account with this username, or None."""
        return self._user(users.c.username == username)

    def create_session(self, token_hash: str, user_id: str, expires_at: datetime) -> None:
        """Store a sign-in session by the hash of its token."""
        with self._write() as conn:
            conn.execute(
                insert(sessions).values(
                    token_hash=token_hash,
                    user_id=user_id,
                    created_at=datetime.now(UTC),
                    expires_at=expires_at,
                )
            )

    def get_session_user(self, token_hash: str) -> StoredUser | None:
        """The account of an unexpired session, or None."""
        with self._read() as conn:
            row = conn.execute(
                select(sessions.c.user_id, sessions.c.expires_at).where(
                    sessions.c.token_hash == token_hash
                )
            ).one_or_none()
        if row is None or _aware(row.expires_at) <= datetime.now(UTC):
            return None
        return self._user(users.c.id == row.user_id)

    def delete_session(self, token_hash: str) -> None:
        """End one session (sign-out)."""
        with self._write() as conn:
            conn.execute(delete(sessions).where(sessions.c.token_hash == token_hash))

    def delete_expired_sessions(self) -> None:
        """Remove sessions past their expiry."""
        with self._write() as conn:
            conn.execute(delete(sessions).where(sessions.c.expires_at <= datetime.now(UTC)))

    # -- consent record (append-only) ----------------------------------------------
    def add_consent_records(
        self,
        user_id: str,
        notice: ConsentNotice,
        decisions: Mapping[str, ConsentStatus],
        evidence: Mapping[str, Any],
    ) -> None:
        """Append one decision per purpose, with the notice it was made on, in one transaction."""
        now = datetime.now(UTC)
        with self._write() as conn:
            known = conn.execute(
                select(consent_notices.c.sha256).where(consent_notices.c.sha256 == notice.sha256)
            ).scalar_one_or_none()
            if known is None:
                conn.execute(
                    insert(consent_notices).values(
                        sha256=notice.sha256,
                        version=notice.version,
                        first_used_at=now,
                        body=notice.model_dump(mode="json"),
                    )
                )
            for purpose, decision in decisions.items():
                conn.execute(
                    insert(consent_records).values(
                        user_id=user_id,
                        purpose=purpose,
                        decision=decision.value,
                        at=now,
                        notice_sha256=notice.sha256,
                        evidence=dict(evidence),
                    )
                )

    def list_consent_records(self, user_id: str) -> list[ConsentRecordRead]:
        """Consent decisions of one user, newest first."""
        r, n = consent_records.c, consent_notices.c
        query = (
            select(r.id, r.purpose, r.decision, r.at, r.notice_sha256, n.version)
            .join(consent_notices, n.sha256 == r.notice_sha256)
            .where(r.user_id == user_id)
            .order_by(r.id.desc())
        )
        with self._read() as conn:
            rows = conn.execute(query).all()
        return [
            ConsentRecordRead(
                id=row.id,
                purpose=row.purpose,
                decision=ConsentStatus(row.decision),
                at=_aware(row.at),
                notice_version=row.version,
                notice_sha256=row.notice_sha256,
            )
            for row in rows
        ]

    def get_consent_evidence(self, record_id: int) -> dict[str, Any] | None:
        """Stored evidence of one decision and the notice text it was made on; for audits."""
        r, n = consent_records.c, consent_notices.c
        query = (
            select(r.evidence, n.body)
            .join(consent_notices, n.sha256 == r.notice_sha256)
            .where(r.id == record_id)
        )
        with self._read() as conn:
            row = conn.execute(query).one_or_none()
        return None if row is None else {"evidence": row.evidence, "notice": row.body}

    # -- voice profiles --------------------------------------------------------
    def create_voice_profile(
        self, profile_id: str, name: str, at: datetime, user_id: str | None = None
    ) -> None:
        """Insert a profile with an empty version 1, owned by ``user_id``."""
        body = VoiceProfileVersion().model_dump(mode="json")
        with self._write() as conn:
            conn.execute(
                insert(voice_profiles).values(
                    id=profile_id, name=name, created_at=at, user_id=user_id
                )
            )
            conn.execute(
                insert(voice_profile_versions).values(
                    profile_id=profile_id, version=1, created_at=at, body=body
                )
            )

    def add_voice_profile_version(
        self, profile_id: str, version: int, body: VoiceProfileVersion, at: datetime
    ) -> bool:
        """Insert a version; False when that version number already exists (a concurrent edit)."""
        try:
            with self._write() as conn:
                conn.execute(
                    insert(voice_profile_versions).values(
                        profile_id=profile_id,
                        version=version,
                        created_at=at,
                        body=body.model_dump(mode="json"),
                    )
                )
        except IntegrityError:
            return False
        return True

    def get_voice_profile(
        self, profile_id: str, version: int | None = None
    ) -> VoiceProfileRead | None:
        """A profile at a version (the latest when None), or None."""
        v = voice_profile_versions.c
        query = _VOICE_PROFILE_ROWS.where(voice_profiles.c.id == profile_id)
        if version is None:
            query = query.order_by(v.version.desc())
        else:
            query = query.where(v.version == version)
        with self._read() as conn:
            row = conn.execute(query.limit(1)).first()
        return _voice_profile(row) if row is not None else None

    def list_voice_profiles(self, user_id: str | None = None) -> list[VoiceProfileRead]:
        """Profiles at their latest version, by name; only those of ``user_id`` when given."""
        v = voice_profile_versions.c
        latest = (
            select(v.profile_id, func.max(v.version).label("version"))
            .group_by(v.profile_id)
            .subquery()
        )
        query = _VOICE_PROFILE_ROWS.join(
            latest, (latest.c.profile_id == v.profile_id) & (latest.c.version == v.version)
        )
        if user_id is not None:
            query = query.where(voice_profiles.c.user_id == user_id)
        with self._read() as conn:
            rows = conn.execute(query).all()
        return sorted((_voice_profile(row) for row in rows), key=lambda p: p.name)


# a profile joined to its versions: one row per (profile, version)
_VOICE_PROFILE_ROWS = select(
    voice_profiles.c.id,
    voice_profiles.c.name,
    voice_profiles.c.created_at,
    voice_profiles.c.user_id,
    voice_profile_versions.c.version,
    voice_profile_versions.c.body,
).join(voice_profile_versions, voice_profile_versions.c.profile_id == voice_profiles.c.id)


def _voice_profile(row: Any) -> VoiceProfileRead:
    body = VoiceProfileVersion.model_validate(row.body)
    return VoiceProfileRead(
        id=row.id,
        name=row.name,
        created_at=_aware(row.created_at),
        user_id=row.user_id,
        version=row.version,
        variants=body.variants,
    )
