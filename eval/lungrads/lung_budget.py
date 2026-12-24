"""What the paid runs cost, and a cap that stops them before the owner's limit.

The owner allowed at most 50,000 VND over every run of the evaluation, retries and trials
included (decision D4, 2026-12-24). Every paid call reserves its worst case first, in a file
that all runs of all worktrees on this machine share. A copy of the repository elsewhere has its own.
"""

import json
import os
import subprocess
import sys
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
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


@contextmanager
def _locked(path: Path) -> Iterator[None]:
    """One thread of one process at a time; the system frees the lock when a process dies."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a+b") as f:
        if sys.platform == "win32":
            import msvcrt

            while True:  # LK_LOCK gives up after 10 s
                try:
                    f.seek(0)
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    time.sleep(0.005)
            try:
                yield
            finally:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(f, fcntl.LOCK_EX)
            yield  # closing the file frees it


class Ledger:
    """What was spent and what may still be, in one file that every run shares.

    A call writes its reservation before it is made and its cost after. The file is read again
    under a lock each time, so runs side by side see each other. A reservation nobody settled (the
    run crashed or was stopped) stays counted in full: that call may have been billed.
    """

    def __init__(self, path: Path, limit_vnd: float = OWNER_LIMIT_VND) -> None:
        if limit_vnd > OWNER_LIMIT_VND:
            raise ValueError("the owner's limit is 50,000 VND in total")
        self.path, self.limit_vnd = path, limit_vnd
        self._lock = path.with_suffix(".lock")
        self.rows: list[dict[str, Any]] = []  # calls that ended
        self.held: dict[str, float] = {}  # reservations not settled, by id
        self._read()

    def _read(self) -> None:
        text = self.path.read_text("utf-8") if self.path.exists() else ""
        rows, held = [], {}
        try:
            for line in text.splitlines():
                row = json.loads(line)
                if "reserves" in row:
                    held[row["reserves"]] = float(row["vnd"])
                    continue
                held.pop(row.get("settles"), None)
                float(row["vnd"])
                rows.append(row)
        except (ValueError, KeyError, TypeError) as err:
            raise BudgetError(f"{self.path} cannot be read, so no call is allowed: {err}") from err
        self.rows, self.held = rows, held

    def _append(self, row: dict[str, Any]) -> None:
        with open(self.path, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(row) + "\n")
            f.flush()
            os.fsync(f.fileno())

    @property
    def held_vnd(self) -> float:
        return sum(self.held.values())

    @property
    def spent_vnd(self) -> float:
        """The cost of the calls that ended, and the most the others can cost."""
        return sum(r["vnd"] for r in self.rows) + self.held_vnd

    def reserve(self, vnd: float) -> str:
        """Set aside the most a call can cost, or refuse it. Returns the id to settle."""
        with _locked(self._lock):
            self._read()
            if self.spent_vnd + vnd > self.limit_vnd:
                raise BudgetError(
                    f"{self.spent_vnd:.0f} VND spent, {self.held_vnd:.0f} of it held for calls not "
                    f"settled: a call of up to {vnd:.0f} could pass {self.limit_vnd:.0f}"
                )
            key = uuid.uuid4().hex
            self._append({"reserves": key, "vnd": round(vnd, 4)})
            self.held[key] = vnd
        return key

    def settle(self, key: str, vnd: float, **row: Any) -> None:
        """Replace a reservation by what the call cost."""
        with _locked(self._lock):
            self._append({**row, "vnd": round(vnd, 4), "settles": key})
            self._read()
