"""Every code of the Lung-RADS result has a text for the physician (design of 2026-12-24, C4).

The API keeps its stable codes; the texts come next to them in the field definitions.
"""

import re
from collections.abc import Iterable

import pytest

from app.domain.lungrads.models import Notice, ZeroReason
from app.schemas.findings import FieldStatus
from tests.unit.domain.lungrads.test_report_completeness import SYSTEMS, run

CODE = re.compile(r"[A-Z]{2,}_[A-Z]|[a-z]+[._][a-z]+")


@pytest.mark.parametrize(
    ("form_id", "proposed"),
    [
        ("lungrads-2022", range(1, 8)),
        ("lungrads-2026", (1, 4, 6, 7, 8, 9, 10, 11, 12, 13, 14)),
    ],
)
@pytest.mark.parametrize("group", ["notices", "zero_reasons", "awaiting_review"])
def test_every_code_has_a_text(form_id: str, proposed: Iterable[int], group: str) -> None:
    codes = {
        "notices": [n.value for n in Notice],
        "zero_reasons": [z.value for z in ZeroReason],
        "awaiting_review": [f"P{i}" for i in proposed],
    }[group]
    texts = SYSTEMS[form_id].field_definitions()["lungrads"]["texts"][group]
    assert set(texts) == set(codes)
    for text in texts.values():
        assert text and not CODE.search(text), text


def test_a_provisional_mismatch_names_the_missing_fields_by_their_label() -> None:
    values = {
        "exam.comparison": "none",
        "lungs.nodule_count": "multiple_lt10",
        "nodules.1.attenuation": "part_solid",
        "nodules.1.mean_diameter_mm": 5,
        "nodules.1.evolution": "new",
        "nodules.2.series": 3,
        "impression.category": "4B",
    }
    _, issues, _ = run(values, status=FieldStatus.SUGGESTED)
    (issue,) = [i for i in issues if i.code == "LUNGRADS_MISMATCH_PROVISIONAL"]
    assert "Nốt 1: đường kính trung bình phần đặc" in issue.message
    assert "Nốt 2: tỷ trọng" in issue.message
    assert not CODE.search(issue.message), issue.message


def test_no_reminder_shows_a_code_or_a_field_path() -> None:
    for issue in run({"nodules.1.series": 1, "lungs.nodule_count": "single"})[1]:
        assert not CODE.search(issue.message), issue.message
