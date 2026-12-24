"""What the paid runs cost, and a cap that stops them before the owner's limit.

The owner allowed at most 50,000 VND over every run of the evaluation, retries and trials
included (decision D4, 2026-12-24). Every paid call reserves its worst case first; the ledger is
one line per request and is read again at the start of a run, so several runs share one limit.
"""

import json
import threading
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


class Ledger:
    """Money spent so far, kept in a file, plus what the calls under way may still cost."""

    def __init__(self, path: Path, limit_vnd: float = OWNER_LIMIT_VND) -> None:
        if limit_vnd > OWNER_LIMIT_VND:
            raise ValueError("the owner's limit is 50,000 VND in total")
        self.path, self.limit_vnd = path, limit_vnd
        self._reserved = 0.0
        self._lock = threading.Lock()
        self.rows: list[dict[str, Any]] = []
        if path.exists():
            self.rows = [json.loads(x) for x in path.read_text("utf-8").splitlines() if x]

    @property
    def spent_vnd(self) -> float:
        return sum(r["vnd"] for r in self.rows)

    def reserve(self, vnd: float) -> None:
        """Set aside the most a call can cost, or refuse it."""
        with self._lock:
            if self.spent_vnd + self._reserved + vnd > self.limit_vnd:
                raise BudgetError(
                    f"{self.spent_vnd:.0f} VND spent, {self._reserved:.0f} under way: a call of up "
                    f"to {vnd:.0f} could pass {self.limit_vnd:.0f}"
                )
            self._reserved += vnd

    def settle(self, reserved: float, vnd: float, **row: Any) -> None:
        """Replace a reservation by what the call cost, and write it down."""
        with self._lock:
            self._reserved -= reserved
            self.rows.append({**row, "vnd": round(vnd, 4)})
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(self.rows[-1]) + "\n")
