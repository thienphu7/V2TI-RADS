"""What the paid runs cost, and a cap that stops them before the owner's limit.

The owner allowed at most 50,000 VND over every run of the evaluation, retries and trials
included (decision D4, 2026-12-24). Reservations and receipts share a SQLite ledger across workers
and processes. A stopped process leaves its reservation in the ledger because it may be billed.
"""

import json
import math
import sqlite3
import subprocess
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Any

OWNER_LIMIT_VND = 50_000


class BudgetError(RuntimeError):
    """The next call could pass the limit; it was not made."""


def cost_vnd(model: str, prompt: int, cached: int, output: int, prices: dict[str, Any]) -> float:
    """List price of one call in VND; ``cached`` prompt tokens are part of ``prompt``."""
    p = prices["llm"][model]
    usd = (prompt - cached) * p["in"] + cached * p["cached_in"] + output * p["out"]
    return usd / 1e6 * prices["vnd_per_usd"]


def shared_ledger(folder: Path) -> Path:
    """The one ledger of this repository, the same file from every worktree.

    It is in the git folder the worktrees share, so removing a worktree does not lose it.
    """
    git = ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"]
    out = subprocess.run(git, cwd=folder, check=True, capture_output=True, encoding="utf-8")
    return Path(out.stdout.strip()) / "lungrads-eval" / "ledger.jsonl"


def old_worktree_ledgers(folder: Path, relative_dir: Path) -> list[Path]:
    """Find ledgers at the pre-migration location in every worktree of this clone."""
    result = subprocess.run(
        ["git", "worktree", "list", "--porcelain", "-z"],
        cwd=folder,
        check=True,
        capture_output=True,
        encoding="utf-8",
    )
    paths = []
    for field in result.stdout.split("\0"):
        if field.startswith("worktree "):
            directory = Path(field.removeprefix("worktree ")) / relative_dir
            paths.extend(
                path.resolve()
                for path in (directory / "ledger.jsonl", directory / "ledger.sqlite3")
                if path.is_file()
            )
    return paths


class Ledger:
    """Share one cap among runners using the same local ledger."""

    def __init__(self, path: Path, limit_vnd: float = OWNER_LIMIT_VND) -> None:
        if not 0 <= limit_vnd <= OWNER_LIMIT_VND:
            raise ValueError("the budget must be between 0 and 50,000 VND")
        legacy = path.resolve()
        self.path = legacy.with_suffix(".sqlite3")
        self.limit_vnd = limit_vnd
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("PRAGMA user_version").fetchone()[0] == 0:
                db.execute(
                    "CREATE TABLE entries (id INTEGER PRIMARY KEY, "
                    "amount REAL NOT NULL, receipt TEXT)"
                )
                if legacy.exists():
                    for line in legacy.read_text("utf-8").splitlines():
                        if line.strip():
                            amount = json.loads(line)["vnd"]
                            if not math.isfinite(amount) or amount < 0:
                                raise ValueError("invalid amount in existing budget ledger")
                            db.execute(
                                "INSERT INTO entries (amount, receipt) VALUES (?, ?)",
                                (amount, line),
                            )
                db.execute("PRAGMA user_version = 1")

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self.path, timeout=15)) as db, db:
            yield db

    @property
    def rows(self) -> list[dict[str, Any]]:
        """Settled receipts from all runs, including imported JSONL history."""
        with self._connect() as db:
            return [
                json.loads(receipt)
                for (receipt,) in db.execute(
                    "SELECT receipt FROM entries WHERE receipt IS NOT NULL ORDER BY id"
                )
            ]

    @property
    def spent_vnd(self) -> float:
        """Settled cost, excluding outstanding reservations."""
        return math.fsum(r["vnd"] for r in self.rows)

    def reserve(self, vnd: float) -> int:
        """Atomically reserve the estimated maximum cost and return its entry ID."""
        if not math.isfinite(vnd) or vnd < 0:
            raise ValueError("invalid budget reservation")
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            committed = math.fsum(amount for (amount,) in db.execute("SELECT amount FROM entries"))
            if math.fsum((committed, vnd)) > self.limit_vnd:
                raise BudgetError(
                    f"{committed:.2f} VND spent or reserved: a call of up to "
                    f"{vnd:.2f} could pass {self.limit_vnd:.2f}"
                )
            entry = db.execute("INSERT INTO entries (amount) VALUES (?)", (vnd,)).lastrowid
            assert entry is not None
            return entry

    def settle(self, entry: int, vnd: float, **row: Any) -> None:
        """Replace this reservation with a receipt, keeping the actual amount."""
        if not math.isfinite(vnd) or vnd < 0:
            raise ValueError("invalid settled cost")
        receipt = json.dumps({**row, "vnd": vnd})
        with self._connect() as db:
            updated = db.execute(
                "UPDATE entries SET amount = ?, receipt = ? WHERE id = ? AND receipt IS NULL",
                (vnd, receipt, entry),
            )
            if updated.rowcount != 1:
                raise ValueError("reservation does not exist or has already been settled")
