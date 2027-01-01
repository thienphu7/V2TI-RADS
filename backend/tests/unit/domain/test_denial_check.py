"""The denial check for any form: its own normal values, its own message."""

from app.domain.common.extraction_result import ExtractionResult
from app.domain.common.negation import DenialCheck
from app.forms.ontology import parse_pack_ontology
from app.schemas.findings import Evidence, FieldState, FieldStatus, FieldValue, Suggestion

ONTO = parse_pack_ontology(
    {
        "ontology_version": "0.1-draft",
        "extraction_schema_version": "0.1",
        "standard": {"rules_version": "TEST", "source": "made up"},
        "fields": {
            "vesicles.status": {
                "label": "Túi tinh",
                "kind": "choice",
                "values": {
                    "normal": {"label": "Bình thường", "say": ["túi tinh bình thường"]},
                    "invaded": {"label": "Xâm lấn", "say": ["xâm lấn túi tinh"]},
                },
            },
            "nodule.extension": {"label": "Xâm lấn ngoài vỏ bao", "kind": "flag"},
            "exam.contrast": {"label": "Có tiêm thuốc", "kind": "flag"},
        },
    }
)
CHECK = DenialCheck(
    ONTO,
    {"vesicles.status": frozenset({"normal"}), "nodule.extension": frozenset({False})},
)


def found(value: FieldValue, quote: str) -> Suggestion:
    evidence = Evidence(
        segment_id="s1", quote=quote, phrase=quote, rule="slm:m", rule_label="AI", source="slm"
    )
    return Suggestion(value=value, evidence=evidence)


def test_only_the_fields_the_form_lists_are_checked() -> None:
    read = ExtractionResult(
        suggestions={
            "vesicles.status": found("invaded", "không xâm lấn túi tinh"),
            "nodules.1.extension": found(True, "không xâm lấn ra ngoài vỏ bao"),
            # not listed: "không" is how this one is said
            "exam.contrast": found(True, "không rõ có tiêm thuốc"),
        },
        nodule_ids=[1],
        nodule_evidence={},
    )
    kept = CHECK.withhold(read)
    assert set(kept.suggestions) == {"exam.contrast"}
    assert set(kept.denied) == {"vesicles.status", "nodules.1.extension"}


def test_the_reminder_has_the_code_and_words_of_the_form() -> None:
    held = {"vesicles.status": found("invaded", "không xâm lấn túi tinh")}
    missing = {
        "vesicles.status": FieldState(
            path="vesicles.status", value=None, status=FieldStatus.MISSING
        )
    }
    [issue] = CHECK.issues(held, missing, {}, "TEST_DENIED", "{where}{feature} / {quote}")
    assert issue.code == "TEST_DENIED"
    assert issue.message == "Túi tinh: Xâm lấn / không xâm lấn túi tinh"
