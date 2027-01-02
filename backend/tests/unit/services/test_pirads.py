"""PI-RADS from the LLM's answer to the printed report, over the API."""

import pytest

from tests.pack_case import Read, read  # noqa: F401  (a fixture)

PZ = {"zone": "peripheral", "side": "right", "size": {"long_mm": 9, "short_mm": 7}}


@pytest.fixture
def form() -> str:
    return "pirads-2-1"


def test_a_positive_dce_raises_an_equivocal_peripheral_lesion(read: Read) -> None:  # noqa: F811
    case = read({}, {**PZ, "t2w": "3", "dwi": "3", "dce": "positive"})
    assert case.view()["result"]["computed_category"] == "4"
    assert "Tổn thương 1, vùng ngoại vi, bên phải: PI-RADS 4." in case.text("conclusion")
    case.put("nodules.1.dce", "negative")
    assert case.view()["result"]["category"] == "3"


def test_two_scores_are_not_a_category(read: Read) -> None:  # noqa: F811
    case = read({}, {**PZ, "t2w": "4", "dwi": "3"})
    view = case.view()
    assert view["result"]["category"] is None
    assert view["result"]["missing"] == ["nodules.1.dce"]


def test_without_contrast_dce_is_not_asked_for(read: Read) -> None:  # noqa: F811
    case = read({"exam__protocol": "bpmri"}, {**PZ, "t2w": "3", "dwi": "3"})
    assert case.view()["result"]["category"] == "3"
    assert case.text("technique").count("tiêm thuốc") == 1  # not "sau tiêm thuốc" as well
    assert "không tiêm thuốc" in case.text("technique")


def test_psa_density_needs_psa_and_a_volume(read: Read) -> None:  # noqa: F811
    size = {"ap_mm": 40, "height_mm": 40, "width_mm": 50}
    alone = read({"prostate__size": size})
    assert alone.view()["result"]["measures"] == {"prostate.volume_ml": 41.6}
    both = read({"prostate__size": size, "exam__psa_ng_ml": 8.3})
    assert both.view()["result"]["measures"]["prostate.psa_density"] == 0.2
    assert "mật độ PSA" in both.text("description").replace("Mật", "mật")


def test_after_treatment_no_category_is_printed(read: Read) -> None:  # noqa: F811
    case = read({"exam__prior_treatment": True}, {**PZ, "dwi": "5", "physician_category": "5"})
    assert case.view()["result"]["applicable"] is False
    conclusion = case.text("conclusion")
    assert "Không áp dụng PI-RADS" in conclusion and "PI-RADS 5" not in conclusion


def test_only_the_final_category_was_read(read: Read) -> None:  # noqa: F811
    """Nothing is computed beside it; it is printed, and signing waits for the physician."""
    case = read({"impression__category": "4", "prostate__suspicious_lesion": "present"})
    assert case.view()["result"]["computed_category"] is None
    assert "Phân loại: PI-RADS 4" in case.text("conclusion")
    assert "CATEGORY_NOT_CONFIRMED" in case.codes("error")
    case.put("impression.category", "4")
    assert not case.codes("error")
    assert case.view()["result"]["category_source"] == "physician"
