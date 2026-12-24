"""An abnormal value whose quote denies it gets a reminder (spec 2026-12-24, C6)."""

import pytest

from app.domain.lungrads.negation import denied, negated_quote_issues
from app.forms import pack_ontology
from app.schemas.findings import Evidence, FieldState, FieldStatus, FieldValue

FORMS = "data/forms"

ONTO, _ = pack_ontology(FORMS, "lungrads-2022")


def state(path: str, value: FieldValue, quote: str, **kw) -> FieldState:
    evidence = Evidence(
        segment_id="s1", quote=quote, phrase=quote, rule="slm:m", rule_label="AI", source="slm"
    )
    return FieldState(path=path, value=value, status=FieldStatus.SUGGESTED, evidence=evidence, **kw)


@pytest.mark.parametrize(
    ("key", "value", "quote"),
    [
        ("pleura.findings", ["effusion"], "không thấy tràn dịch màng phổi"),
        ("pleura.findings", ["effusion", "pneumothorax"], "không tràn dịch, tràn khí màng phổi"),
        ("pleura.findings", ["effusion"], "tràn dịch màng phổi không có"),
        ("pleura.status", "abnormal", "Không thấy bất thường khoang màng phổi"),
        ("lymph.mediastinal_hilar", "present", "không có hạch to trung thất"),
        ("coronary.calcification", "mild", "mạch vành không vôi hóa"),
        ("aorta.status", "enlarged", "động mạch chủ không giãn"),
        ("lungs.other_findings", ["emphysema"], "chưa thấy giãn phế nang"),
        ("lungs.nodule_count", "single", "không thấy nốt"),
        ("nodule.fat", "present", "không chứa mỡ"),
        ("nodule.margin", "spiculated", "bờ không có tua gai"),
        ("nodule.cavitary", True, "không tạo hang"),
        ("airway.nodule", "subsegmental", "không thấy nốt trong lòng phế quản"),
        ("exam.known_lung_cancer", True, "chưa từng chẩn đoán ung thư phổi"),
    ],
)
def test_an_abnormal_value_with_a_negated_quote_is_denied(
    key: str, value: FieldValue, quote: str
) -> None:
    assert denied(ONTO, key, value, quote)


@pytest.mark.parametrize(
    ("key", "value", "quote"),
    [
        # the finding's own words hold the negation
        ("nodule.margin", "irregular", "bờ không đều"),
        ("nodule.margin", "ill_defined", "bờ không rõ"),
        ("nodule.margin", "ill_defined", "giới hạn không rõ"),
        ("nodule.calcification", "nonspecific", "vôi hóa không đặc hiệu"),
        ("lungs.fully_evaluable", "no", "không đánh giá được toàn bộ phổi"),
        ("nodule.evolution", "new", "không thấy trên phim cũ"),
        ("exam.comparison", "none", "không có phim cũ"),
        # normal values are said with a negation
        ("pleura.status", "normal", "không thấy tràn dịch màng phổi"),
        ("lymph.mediastinal_hilar", "absent", "không có hạch to"),
        ("nodule.cavitary", False, "không tạo hang"),
        ("lungs.nodule_count", "none", "không thấy nốt"),
        ("pleura.findings", [], "không tràn dịch"),
        # said, then something else denied
        ("pleura.findings", ["effusion"], "tràn dịch màng phổi phải, không tràn khí"),
        ("lungs.other_findings", ["infection"], "đông đặc thùy dưới, không loại trừ viêm"),
        ("aorta.status", "enlarged", "giãn động mạch chủ lên không thay đổi so với phim cũ"),
        ("pleura.findings", ["effusion"], "tràn dịch màng phổi lượng ít"),
        ("pleura.findings", ["effusion"], ""),
    ],
)
def test_other_quotes_are_not(key: str, value: FieldValue, quote: str) -> None:
    assert not denied(ONTO, key, value, quote)


def test_the_reminder_names_the_field_and_never_blocks_or_changes_anything() -> None:
    fields = {
        "pleura.findings": state("pleura.findings", ["effusion"], "không tràn dịch màng phổi"),
        "nodules.2.fat": state("nodules.2.fat", "present", "không chứa mỡ"),
    }
    before = {k: v.model_dump() for k, v in fields.items()}
    issues = negated_quote_issues(fields, {2: "Nốt 1"}, ONTO)
    assert [(i.code, i.severity.value, i.field) for i in issues] == [
        ("LUNGRADS_NEGATED_QUOTE", "warning", "pleura.findings"),
        ("LUNGRADS_NEGATED_QUOTE", "warning", "nodules.2.fat"),
    ]
    assert "không tràn dịch màng phổi" in issues[0].message
    assert issues[1].message.startswith("Nốt 1: ") and "có mỡ" in issues[1].message.lower()
    assert {k: v.model_dump() for k, v in fields.items()} == before


def test_a_value_the_physician_set_is_theirs() -> None:
    mine = state("nodules.1.fat", "present", "không chứa mỡ", overridden=True)
    typed = state("nodules.1.fat", "present", "không chứa mỡ").model_copy(update={"evidence": None})
    assert not negated_quote_issues({"nodules.1.fat": mine}, {1: "Nốt 1"}, ONTO)
    assert not negated_quote_issues({"nodules.1.fat": typed}, {1: "Nốt 1"}, ONTO)


def test_the_fields_only_v2026_has_are_watched_too() -> None:
    onto, _ = pack_ontology(FORMS, "lungrads-2026")
    for key, value, quote in [
        ("lungs.consolidation", "segmental_or_lobar", "không có đông đặc"),
        ("nodule.pleural_tenting", True, "không co kéo màng phổi"),
        ("cyst.component", "solid", "không có phần đặc"),
    ]:
        assert denied(onto, key, value, quote)
    assert not denied(onto, "nodule.pleural_tenting", False, "không co kéo màng phổi")
    # a negation is how these two are said
    assert not denied(onto, "nodule.resolved", True, "nốt cũ không còn thấy")
    assert not denied(onto, "nodule.pet_ct_negative", True, "PET/CT không tăng chuyển hóa")
