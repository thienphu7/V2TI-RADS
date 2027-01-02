"""An abnormal value whose quote denies it is left out, with a reminder (spec 2026-12-24, C6)."""

import pytest

from app.domain.common.extraction_result import ExtractionResult
from app.domain.lungrads.negation import lung_denials
from app.forms import pack_ontology
from app.messages.lungrads import MSG
from app.schemas.findings import Evidence, FieldState, FieldStatus, FieldValue, Suggestion

FORMS = "data/forms"

ONTO, _ = pack_ontology(FORMS, "lungrads-2022")
CHECK = lung_denials(ONTO)
REMINDER = ("LUNGRADS_NEGATED_QUOTE", MSG["LUNGRADS_NEGATED_QUOTE"])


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
    assert CHECK.denied(key, value, quote)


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
    assert not CHECK.denied(key, value, quote)


@pytest.mark.parametrize(
    ("value", "quote", "kept"),
    [
        (["emphysema", "fibrosis"], "không thấy giãn phế nang không xơ hóa", []),
        # only the denied finding of a list goes
        (["infection", "emphysema"], "đông đặc thùy dưới, không giãn phế nang", ["infection"]),
        (["fibrosis", "emphysema"], "không giãn phế nang, có xơ hóa", ["fibrosis"]),
        (["fibrosis"], "không giãn phế nang nhưng có xơ hóa", ["fibrosis"]),
        (["fibrosis"], "không tràn dịch, ghi nhận xơ hóa", ["fibrosis"]),
        (["fibrosis"], "không thấy thay đổi của tình trạng xơ hóa", ["fibrosis"]),
        (["emphysema", "fibrosis"], "không giãn phế nang nhưng không xơ hóa", []),
        (["fibrosis"], "không tràn dịch, không ghi nhận xơ hóa", []),
        # words the pack does not know, before the denial: they may be the other finding
        (["other", "emphysema"], "vài dải mờ, không giãn phế nang", ["other"]),
        (["infection", "interstitial_lung_disease"], "không có đông đặc hay dày kẽ", []),
    ],
)
def test_only_the_denied_part_of_a_list_is_withheld(
    value: list[str], quote: str, kept: list[str]
) -> None:
    held = CHECK.denied_part("lungs.other_findings", value, quote)
    assert [v for v in value if v not in (held or [])] == kept


def result_of(**values: tuple[FieldValue, str]) -> ExtractionResult:
    suggestions = {}
    for path, (value, quote) in values.items():
        evidence = state(path, value, quote).evidence
        assert evidence is not None
        suggestions[path] = Suggestion(value=value, evidence=evidence)
    return ExtractionResult(suggestions=suggestions, nodule_ids=[2], nodule_evidence={})


def missing(*paths: str) -> dict[str, FieldState]:
    return {p: FieldState(path=p, value=None, status=FieldStatus.MISSING) for p in paths}


def test_a_denied_value_is_left_out_and_the_reminder_says_so() -> None:
    read = result_of(
        **{
            "pleura.findings": (["effusion"], "không tràn dịch màng phổi"),
            "nodules.2.fat": ("present", "không chứa mỡ"),
            "nodules.2.margin": ("irregular", "bờ không đều"),
        }
    )
    kept = CHECK.withhold(read)
    assert set(kept.suggestions) == {"nodules.2.margin"}
    assert set(kept.denied) == {"pleura.findings", "nodules.2.fat"}
    fields = missing("pleura.findings", "nodules.2.fat")
    issues = CHECK.issues(kept.denied, fields, {2: "Nốt 1"}, *REMINDER)
    assert [(i.code, i.severity.value, i.field) for i in issues] == [
        ("LUNGRADS_NEGATED_QUOTE", "warning", "pleura.findings"),
        ("LUNGRADS_NEGATED_QUOTE", "warning", "nodules.2.fat"),
    ]
    assert "không tràn dịch màng phổi" in issues[0].message
    assert "để trống" in issues[0].message
    assert issues[1].message.startswith("Nốt 1: ") and "có mỡ" in issues[1].message.lower()


def test_the_rest_of_a_list_stays_and_is_still_reminded() -> None:
    path = "lungs.other_findings"
    read = result_of(
        **{path: (["infection", "emphysema"], "đông đặc thùy dưới, không giãn phế nang")}
    )
    kept = CHECK.withhold(read)
    assert kept.suggestions[path].value == ["infection"]
    assert kept.denied[path].value == ["emphysema"]
    left = {path: state(path, ["infection"], "đông đặc")}
    assert CHECK.issues(kept.denied, left, {}, *REMINDER)


def test_the_reminder_ends_once_the_physician_decided_or_removed_the_nodule() -> None:
    kept = CHECK.withhold(result_of(**{"nodules.2.fat": ("present", "không chứa mỡ")}))
    for status, value in ((FieldStatus.CONFIRMED, "absent"), (FieldStatus.UNKNOWN, None)):
        mine = FieldState(path="nodules.2.fat", value=value, status=status)
        assert not CHECK.issues(kept.denied, {"nodules.2.fat": mine}, {2: "Nốt 1"}, *REMINDER)
    assert not CHECK.issues(kept.denied, {}, {}, *REMINDER)


def test_the_fields_only_v2026_has_are_watched_too() -> None:
    onto, _ = pack_ontology(FORMS, "lungrads-2026")
    for key, value, quote in [
        ("lungs.consolidation", "segmental_or_lobar", "không có đông đặc"),
        ("nodule.pleural_tenting", True, "không co kéo màng phổi"),
        ("cyst.component", "solid", "không có phần đặc"),
    ]:
        assert lung_denials(onto).denied(key, value, quote)
    assert not lung_denials(onto).denied("nodule.pleural_tenting", False, "không co kéo màng phổi")
    # a negation is how these two are said
    assert not lung_denials(onto).denied("nodule.resolved", True, "nốt cũ không còn thấy")
    assert not lung_denials(onto).denied(
        "nodule.pet_ct_negative", True, "PET/CT không tăng chuyển hóa"
    )


@pytest.mark.parametrize(
    ("quote", "gone"),
    [
        # nothing is said before the denial: what the quote does not name goes with the rest
        ("không giãn phế nang", ["emphysema", "fibrosis"]),
        # something is: the value the quote does not name may be meant there
        ("có dải mờ, không giãn phế nang", ["emphysema"]),
        # no value is named: the denial is about all of them
        ("nhu mô phổi hai bên không thấy bất thường", ["emphysema", "fibrosis"]),
    ],
)
def test_a_value_its_quote_does_not_name(quote: str, gone: list[str]) -> None:
    assert CHECK.denied_part("lungs.other_findings", ["emphysema", "fibrosis"], quote) == gone


@pytest.mark.parametrize("value", [None, [], ""])
def test_an_empty_value_is_never_denied(value: FieldValue) -> None:
    assert not CHECK.denied("pleura.findings", value, "không tràn dịch")


def test_the_reminder_names_the_field_and_the_values_it_left_out() -> None:
    held = {
        "lungs.other_findings": (["emphysema", "fibrosis"], "không giãn phế nang, xơ hóa"),
        "nodules.2.cavitary": (True, "không tạo hang"),
    }
    read = CHECK.withhold(result_of(**held))
    issues = CHECK.issues(read.denied, missing(*held), {2: "Nốt 1"}, *REMINDER)
    fields = ONTO.fields
    options = ONTO.values_of("lungs.other_findings")
    values = f"{options['emphysema'].label}, {options['fibrosis'].label}"
    named = [i.message.split("“")[1].split("”")[0] for i in issues]
    assert named == [
        f"{fields['lungs.other_findings'].label}: {values}",
        fields["nodule.cavitary"].label,  # yes / no: there is no value to name
    ]
    assert [i.message.startswith("Nốt 1: ") for i in issues] == [False, True]
