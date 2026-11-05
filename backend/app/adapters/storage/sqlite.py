"""SQLite persistence for patients, report cases, their audit trail and custom templates.

Everything stays in one local file; nothing is sent anywhere. Case state is stored as JSON
because it is always read and written as a whole.
"""

import json
import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path

from app.schemas.reports import Patient, ReportEvent, StoredReport
from app.schemas.templates import ReportTemplate

_SCHEMA = """
CREATE TABLE IF NOT EXISTS patients (
    id TEXT PRIMARY KEY,
    body TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reports (
    id TEXT PRIMARY KEY,
    patient_id TEXT NOT NULL REFERENCES patients(id),
    status TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    body TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS report_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    report_id TEXT NOT NULL REFERENCES reports(id),
    at TEXT NOT NULL,
    kind TEXT NOT NULL,
    summary TEXT NOT NULL,
    payload TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_events_report ON report_events(report_id, id);
CREATE TABLE IF NOT EXISTS templates (
    id TEXT PRIMARY KEY,
    body TEXT NOT NULL
);
"""


class SqliteStore:
    """Thread-safe store over one SQLite connection (operations take milliseconds)."""

    def __init__(self, path: str) -> None:
        """Open (and create if needed) the database file; ":memory:" is allowed."""
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.execute("PRAGMA journal_mode = WAL")
        self._conn.executescript(_SCHEMA)
        self._lock = threading.Lock()

    def close(self) -> None:
        """Close the connection."""
        self._conn.close()

    # -- patients --------------------------------------------------------------
    def save_patient(self, patient: Patient) -> None:
        """Insert or replace a patient."""
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO patients (id, body) VALUES (?, ?)",
                (patient.id, patient.model_dump_json()),
            )

    def list_patients(self) -> list[Patient]:
        """All patients by name."""
        with self._lock:
            rows = self._conn.execute("SELECT body FROM patients").fetchall()
        return sorted((Patient.model_validate_json(r[0]) for r in rows), key=lambda p: p.full_name)

    def get_patient(self, patient_id: str) -> Patient | None:
        """One patient or None."""
        with self._lock:
            row = self._conn.execute(
                "SELECT body FROM patients WHERE id = ?", (patient_id,)
            ).fetchone()
        return Patient.model_validate_json(row[0]) if row else None

    # -- reports ---------------------------------------------------------------
    def save_report(self, report: StoredReport) -> None:
        """Insert or replace a case."""
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO reports (id, patient_id, status, updated_at, body) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    report.id,
                    report.patient_id,
                    report.status.value,
                    report.updated_at.isoformat(),
                    report.model_dump_json(),
                ),
            )

    def get_report(self, report_id: str) -> StoredReport | None:
        """One case or None."""
        with self._lock:
            row = self._conn.execute(
                "SELECT body FROM reports WHERE id = ?", (report_id,)
            ).fetchone()
        return StoredReport.model_validate_json(row[0]) if row else None

    def list_reports(self) -> list[StoredReport]:
        """All cases, most recently updated first."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT body FROM reports ORDER BY updated_at DESC"
            ).fetchall()
        return [StoredReport.model_validate_json(r[0]) for r in rows]

    def count_reports(self) -> int:
        """Number of stored cases."""
        with self._lock:
            row = self._conn.execute("SELECT COUNT(*) FROM reports").fetchone()
        return int(row[0])

    # -- audit trail -----------------------------------------------------------
    def add_event(
        self, report_id: str, kind: str, summary: str, payload: dict[str, object] | None = None
    ) -> None:
        """Append an audit entry."""
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO report_events (report_id, at, kind, summary, payload) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    report_id,
                    datetime.now(UTC).isoformat(),
                    kind,
                    summary,
                    json.dumps(payload or {}, ensure_ascii=False, default=str),
                ),
            )

    def list_events(self, report_id: str) -> list[ReportEvent]:
        """Audit trail of a case, newest first."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, at, kind, summary FROM report_events WHERE report_id = ? "
                "ORDER BY id DESC",
                (report_id,),
            ).fetchall()
        return [
            ReportEvent(id=r[0], at=datetime.fromisoformat(r[1]), kind=r[2], summary=r[3])
            for r in rows
        ]

    # -- custom templates ------------------------------------------------------
    def save_template(self, template: ReportTemplate) -> None:
        """Insert or replace a custom template."""
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO templates (id, body) VALUES (?, ?)",
                (template.id, template.model_dump_json()),
            )

    def list_templates(self) -> list[ReportTemplate]:
        """Custom templates."""
        with self._lock:
            rows = self._conn.execute("SELECT body FROM templates").fetchall()
        return [ReportTemplate.model_validate_json(r[0]) for r in rows]

    def delete_template(self, template_id: str) -> None:
        """Remove a custom template."""
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM templates WHERE id = ?", (template_id,))
