"""Local persistence for immutable synthetic completed reports and recoverable metadata."""

import json
import sqlite3
from pathlib import Path

DEFAULT_DATABASE = Path(__file__).resolve().parents[1] / ".local" / "demo-reports.sqlite3"


class ReportStore:
    """Persist completion snapshots independently of browser session lifetime."""

    def __init__(self, path: Path | None = None) -> None:
        """Create the local store without replacing any existing report."""
        path = path or DEFAULT_DATABASE
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(path) as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS reports "
                "(id TEXT PRIMARY KEY, payload TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', "
                "deleted INTEGER NOT NULL DEFAULT 0)"
            )

    def save(self, report: dict[str, str]) -> None:
        """Insert an immutable revision; duplicate completion never overwrites exports."""
        with sqlite3.connect(self.path) as connection:
            connection.execute(
                "INSERT OR IGNORE INTO reports(id,payload) VALUES (?,?)",
                (report["key"], json.dumps(report, ensure_ascii=False)),
            )

    def all(self) -> list[dict[str, str]]:
        """Read snapshots and editable management metadata."""
        with sqlite3.connect(self.path) as connection:
            rows = connection.execute(
                "SELECT payload,note,deleted FROM reports ORDER BY rowid DESC"
            )
            return [
                dict(json.loads(payload), note=note, deleted=str(deleted))
                for payload, note, deleted in rows
            ]

    def set_deleted(self, key: str, deleted: bool) -> None:
        """Move to trash or restore without touching report contents."""
        with sqlite3.connect(self.path) as connection:
            connection.execute("UPDATE reports SET deleted=? WHERE id=?", (int(deleted), key))

    def set_note(self, key: str, note: str) -> None:
        """Change internal notes independently from completed report revisions."""
        with sqlite3.connect(self.path) as connection:
            connection.execute("UPDATE reports SET note=? WHERE id=?", (note, key))
