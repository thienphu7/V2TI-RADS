"""LI-RADS from the LLM's answer to the printed report, over the API."""

from typing import Any

import pytest

from tests.pack_case import Read, read  # noqa: F401  (a fixture)

RISK: dict[str, Any] = {"exam__risk": ["cirrhosis"]}
HCC: dict[str, Any] = {
    "segment": ["s7"], "size": {"long_mm": 28}, "status": "untreated", "aphe": "nonrim",
    "washout": "nonperipheral", "capsule": "none", "growth": "no_prior",
}  # fmt: skip


@pytest.fixture
def form() -> str:
    return "lirads-ctmr-2018"


def test_each_observation_has_its_category_and_the_exam_none(read: Read) -> None:  # noqa: F811
    case = read(RISK, {**HCC, "aphe": "rim"}, HCC)
    conclusion = case.text("conclusion")
    assert "Tổn thương 2, hạ phân thùy VII, kích thước 28 mm: LR-5 (chắc chắn HCC)." in conclusion
    assert "LR-M (ác tính" in conclusion
    assert "Phân loại" not in conclusion
    # the case list shows the one of most concern, which is not the one printed first
    rows = case.client.get("/api/v1/reports", params={"form": "lirads-ctmr-2018"}).json()
    assert next(r for r in rows if r["id"] == case.id)["category"] == "LR-5"


def test_without_a_risk_factor_it_does_not_apply(read: Read) -> None:  # noqa: F811
    case = read({"exam__risk": ["none"]}, HCC)
    assert case.view()["result"]["applicable"] is False
    conclusion = case.text("conclusion")
    assert "Không áp dụng LI-RADS" in conclusion and "LR-5" not in conclusion
    assert "NO_RISK" in case.codes()


def test_an_ancillary_feature_only_suggests(read: Read) -> None:  # noqa: F811
    small = {**HCC, "size": {"long_mm": 15}, "washout": "none", "af_malignant": ["restriction"]}
    case = read(RISK, small)
    lesion = case.view()["nodules"][0]["result"]
    assert (lesion["category"], lesion["notices"]) == ("LR-3", ["ANCILLARY_UP_POSSIBLE"])
    case.put("nodules.1.ancillary_choice", "up")
    assert case.view()["nodules"][0]["result"]["category"] == "LR-4"


def test_growth_that_the_sizes_contradict_is_a_warning(read: Read) -> None:  # noqa: F811
    exam = {**RISK, "exam__comparison": "CLVT", "exam__comparison_date": "2020-01-01"}
    case = read(exam, {**HCC, "growth": "threshold", "prior_size": {"long_mm": 27}})
    assert "GROWTH_MEASURED_BELOW" in case.codes("warning")


def test_a_category_of_the_exam_does_not_block_signing(read: Read) -> None:  # noqa: F811
    """LI-RADS has none, so there would be nothing on the screen to confirm."""
    case = read({**RISK, "impression__category": "LR-5"}, HCC)
    assert not case.codes("error")
    assert "NOT_PRINTED" in case.codes("warning")
