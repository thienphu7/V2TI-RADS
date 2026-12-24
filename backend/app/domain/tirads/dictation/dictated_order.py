"""Sizes in the order the physician dictated them, whatever order the SLM answered in.

The contract names the three sizes ``length``, ``width`` and ``ap``, and an SLM tends to fill
them by meaning: the longest one as the length. The physician reads them off the ultrasound
machine in their own order ("thùy phải 18 16 45"), and the form must show them that way
(owner, 2026-12-09). The sizes are found in the transcript as consecutive numbers; the last
dictation of them wins. Sizes the transcript does not hold in a row are left as the SLM gave them.
"""

import re
from collections import Counter
from collections.abc import Sequence
from typing import TypeVar

from app.schemas.extraction import LobeSize, NoduleSize, TiradsExtraction

_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
_AXES = ("length_mm", "width_mm", "ap_mm")
_Size = TypeVar("_Size", LobeSize, NoduleSize)


def _numbers(line: str) -> list[float]:
    return [float(n.replace(",", ".")) for n in _NUMBER.findall(line)]


def _as_dictated(size: _Size, runs: list[list[float]]) -> _Size:
    values = [getattr(size, a) for a in _AXES]
    held = [v for v in values if v is not None]
    if len(held) < 2 or None in values[: len(held)]:
        return size
    want = Counter(held)
    k = len(held)
    for nums in reversed(runs):  # the last dictation of these sizes wins
        for i in range(len(nums) - k, -1, -1):
            window = nums[i : i + k]
            if Counter(window) == want:
                if window == held:
                    return size
                return size.model_copy(update=dict(zip(_AXES, window, strict=False)))
    return size


def in_dictated_order(ex: TiradsExtraction, lines: Sequence[str]) -> TiradsExtraction:
    """``ex`` with every lobe and nodule size in the order the transcript dictates it.

    ``lines`` are read as the SLM read them (digits, see ``slm_input``).
    """
    runs = [_numbers(line) for line in lines]
    gland = ex.gland.model_copy(
        update={
            "right_lobe": _as_dictated(ex.gland.right_lobe, runs),
            "left_lobe": _as_dictated(ex.gland.left_lobe, runs),
        }
    )
    nodules = [
        n.model_copy(update={"size": _as_dictated(n.size, runs)}) if n.size else n
        for n in ex.nodules
    ]
    return ex.model_copy(update={"gland": gland, "nodules": nodules})
