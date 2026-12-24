"""Files derived from the ontology: extraction JSON Schema, rules JSON and a Cypher graph.

They are committed so that tools outside the app (Ollama's ``format``, the benchmark, Neo4j,
reviewers) can read them; ``python -m app.forms.tirads.export`` rewrites them and a test fails when
a committed copy no longer matches the ontology.
"""

import json
from typing import Any

from app.forms.tirads.model import NODULE_PREFIX, NotIn, Ontology
from app.schemas.assessment import TiradsAssessment

JsonDict = dict[str, Any]
# The path is the one before the ontology joined its pack (data/forms/tirads-acr-2017/). It is part
# of the answer schema the LLM receives, so changing it would change the request version, and every
# benchmark result is filed under that version.
GENERATED_NOTE = "GENERATED from data/ontology/tirads.yaml by `make ontology`; do not edit."

_NULLABLE_NUMBER: JsonDict = {"type": ["number", "null"], "minimum": 0}
_EVIDENCE: JsonDict = {"type": ["string", "null"]}
_TEXT: JsonDict = {"type": ["string", "null"]}
_FLAG: JsonDict = {"type": ["boolean", "null"]}


def _described(onto: Ontology, key: str, base: JsonDict) -> JsonDict:
    """``base`` with the ontology's description of ``key`` (label when it has none)."""
    spec = onto.field(key)
    return {"description": _describe(onto, key) or spec.label, **base}


def _describe(onto: Ontology, key: str) -> str | None:
    """Field description followed by "value = meaning" for every value that has a gloss."""
    spec = onto.field(key)
    glosses = "; ".join(f"{v} = {val.gloss}" for v, val in spec.values.items() if val.gloss)
    parts = [p for p in (spec.description, glosses) if p]
    return ". ".join(parts) + "." if parts else None


def _enum(onto: Ontology, key: str) -> list[str | None]:
    return [*onto.values(key), None]


def _choice(onto: Ontology, key: str) -> JsonDict:
    out: JsonDict = {}
    if desc := _describe(onto, key):
        out["description"] = desc
    out.update({"type": ["string", "null"], "enum": _enum(onto, key)})
    return out


def _valued(onto: Ontology, key: str, multi: bool = False) -> JsonDict:
    """A nodule field as {value, evidence}."""
    if multi:
        value: JsonDict = {
            "type": ["array", "null"],
            "minItems": 1,
            "uniqueItems": True,
            "items": {"type": "string", "enum": list(onto.values(key))},
        }
    else:
        value = {"type": ["string", "null"], "enum": _enum(onto, key)}
    out: JsonDict = {}
    if desc := _describe(onto, key):
        out["description"] = desc
    out.update(_object({"value": value, "evidence": _EVIDENCE}))
    return out


def _object(properties: JsonDict) -> JsonDict:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": list(properties),
        "properties": properties,
    }


def _dims(evidence: bool, description: str | None = None) -> JsonDict:
    props: JsonDict = {k: dict(_NULLABLE_NUMBER) for k in ("length_mm", "width_mm", "ap_mm")}
    if evidence:
        props["evidence"] = _EVIDENCE
    out: JsonDict = {"description": description} if description else {}
    out.update(_object(props))
    return out


def _location(onto: Ontology) -> JsonDict:
    return _object(
        {
            "lobe": {"type": ["string", "null"], "enum": _enum(onto, "nodule.lobe")},
            "segment": _choice(onto, "nodule.segment"),
            "relation": _described(onto, "nodule.detail", _TEXT),
            "evidence": _EVIDENCE,
        }
    )


def _nodule(onto: Ontology) -> JsonDict:
    n = NODULE_PREFIX
    return _object(
        {
            "nodule_id": {
                "description": "Số thứ tự 1, 2, 3… theo thứ tự xuất hiện trong transcript.",
                "type": "integer",
                "minimum": 1,
            },
            "location": _location(onto),
            "size": _dims(
                True,
                "length = dọc (trên–dưới), width = ngang, ap = trước–sau. Quy về mm (1,2 cm → 12)."  # noqa: RUF001
                " Nếu bác sĩ chỉ nói một kích thước thì điền vào length_mm.",
            ),
            "volume_ml": _described(onto, "nodule.volume", _NULLABLE_NUMBER),
            **{
                name: _valued(onto, n + name, multi=onto.field(n + name).kind == "multi")
                for name in (
                    "composition",
                    "predominant",
                    "echogenicity",
                    "shape",
                    "margin",
                    "definition",
                    "echogenic_foci",
                )
            },
            "foci_unspecified": _described(onto, "nodule.foci_unspecified", _FLAG),
            "physician_tirads": _valued(onto, n + "physician_tirads"),
            "other_description": {
                "description": "Mô tả khác của nốt ngoài 5 nhóm ACR (vd tăng sinh mạch, viền halo)."
                " Văn bản tự do.",
                **_TEXT,
            },
        }
    )


def _non_mass(onto: Ontology) -> JsonDict:
    kinds = [v for v, val in onto.field("nodule.kind").values.items() if not val.nodule_only]
    glosses = "; ".join(f"{v} = {onto.field('nodule.kind').values[v].gloss}" for v in kinds)
    return _object(
        {
            "kind": {"description": glosses + ".", "type": "string", "enum": kinds},
            "location": _location(onto),
            "size": _dims(True),
            "margin": _valued(onto, "nodule.margin"),
            "definition": _valued(onto, "nodule.definition"),
        }
    )


def _lymph(onto: Ontology) -> JsonDict:
    side = _object(
        {
            "impression": _choice(onto, "lymph.status"),
            "description": {
                "description": "Mô tả hạch bên này (nhóm, số lượng, kích thước).",
                **_TEXT,
            },
        }
    )
    out: JsonDict = {
        "description": "Hạch cổ theo từng bên. 'không thấy hạch bệnh lý vùng cổ hai bên' -> cả"
        " hai bên impression = normal."
    }
    out.update(
        _object(
            {
                "right": side,
                "left": side,
                "unsided_description": {"description": "Mô tả hạch không nói rõ bên.", **_TEXT},
            }
        )
    )
    return out


def extraction_schema(onto: Ontology) -> JsonDict:
    """JSON Schema of the SLM extraction output (no $ref, so Ollama can use it as `format`)."""
    version = onto.extraction_schema_version
    gland = _object(
        {
            "right_lobe": _dims(False),
            "left_lobe": _dims(False),
            "right_lobe_volume_ml": _described(onto, "gland.right_lobe_volume", _NULLABLE_NUMBER),
            "left_lobe_volume_ml": _described(onto, "gland.left_lobe_volume", _NULLABLE_NUMBER),
            "isthmus_thickness_mm": dict(_NULLABLE_NUMBER),
            "echotexture": _choice(onto, "gland.echotexture"),
            "vascularity": _choice(onto, "gland.vascularity"),
            "moves_on_swallowing": _described(onto, "gland.mobility", _FLAG),
        }
    )
    postop = _object(
        {
            "procedure": _choice(onto, "postop.procedure"),
            "remnant": _choice(onto, "postop.remnant"),
            "bed": _described(onto, "postop.bed", _TEXT),
        }
    )
    body = _object(
        {
            "schema_version": {"const": version},
            "gland": {"description": "Đánh giá chung tuyến giáp.", **gland},
            "nodules": {
                "description": "Mỗi nốt một phần tử, theo thứ tự bác sĩ mô tả. Mảng rỗng = bác sĩ"
                " nói không có nốt hoặc không nhắc tới nốt.",
                "type": "array",
                "items": _nodule(onto),
            },
            "non_mass_lesions": {
                "description": _describe(onto, "nodule.kind"),
                "type": "array",
                "items": _non_mass(onto),
            },
            "lymph_nodes": _lymph(onto),
            "comparison": _described(onto, "comparison", _TEXT),
            "postop": {
                "description": "Sau phẫu thuật tuyến giáp; mọi trường null nếu không nói.",
                **postop,
            },
            "other_findings": {
                "description": "Phát hiện khác ngoài nốt và hạch (vd tuyến giáp to lan tỏa, nghi"
                " viêm giáp).",
                **_TEXT,
            },
            "physician_impression": {
                "description": "Kết luận bác sĩ nói ra, giữ nguyên ý (không tự soạn).",
                **_TEXT,
            },
        }
    )
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": f"voice2rads/tirads_extraction/{version}",
        "$comment": GENERATED_NOTE,
        "title": "Voice2RADS – Kết quả trích xuất (output của LLM)",  # noqa: RUF001
        "description": (
            "Đầu ra của LLM khi đọc transcript lời bác sĩ. QUY ƯỚC: (1) Mọi key đều bắt buộc có"
            " mặt; giá trị null = bác sĩ KHÔNG nhắc tới, giá trị tường minh (vd 'none', 'smooth')"
            " = bác sĩ CÓ nói. (2) LLM chỉ trích xuất, KHÔNG tính điểm, KHÔNG suy diễn đặc điểm"
            " bác sĩ không nói. Điểm TR do rule engine tính. (3) Kích thước luôn quy về mm."
            " (4) 'evidence' là đoạn nguyên văn trong transcript làm căn cứ. Mọi enum sinh từ"
            f" ontology {onto.ontology_version}. Schema cố ý không dùng $ref để truyền thẳng vào"
            " tham số 'format' của Ollama."
        ),
        **body,
    }


def assessment_schema(onto: Ontology) -> JsonDict:
    """JSON Schema of the rule-engine output, generated from the Pydantic contract."""
    schema = TiradsAssessment.model_json_schema(mode="serialization")
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "voice2rads/tirads_assessment/1.1",
        "$comment": (
            "GENERATED from app.schemas.assessment.TiradsAssessment by `make ontology`;"
            f" do not edit. Rules {onto.standard.rules_version}."
        ),
        **schema,
    }


def rules_document(onto: Ontology) -> JsonDict:
    """Readable rules JSON (points, levels, thresholds) for people and tools outside the app."""
    sc = onto.scoring
    defaults = sc.undescribed_defaults
    return {
        "_generated": GENERATED_NOTE,
        "rules_version": onto.standard.rules_version,
        "source": onto.standard.source,
        "points": onto.points(),
        "echogenic_foci_additive": sc.echogenic_foci_additive,
        "exempt_compositions": {
            "_note": sc.exempt_compositions.note,
            "values": list(sc.exempt_compositions.values),
        },
        "undescribed_defaults": {
            "_note": defaults.note,
            "applies_to": [dict(m) for m in defaults.applies_to],
            "values": {k: v if isinstance(v, str) else list(v) for k, v in defaults.values.items()},
        },
        "tr_levels": [t.model_dump() for t in sc.tr_levels],
        "_tr_levels_note": sc.tr_levels_note,
        "recommendations_mm": {k: v.model_dump() for k, v in sc.recommendations_mm.items()},
        "follow_up_schedule": dict(sc.follow_up_schedule),
        "fna_always": {
            "_note": sc.fna_always.note,
            "rules": [r.model_dump(mode="json") for r in sc.fna_always.rules],
        },
        "constraints": [
            c.model_dump(mode="json", by_alias=True, exclude_none=True) for c in onto.constraints
        ],
        "inferences": [i.model_dump(mode="json") for i in onto.inferences],
    }


def _q(text: object) -> str:
    """Cypher string literal."""
    return json.dumps(text, ensure_ascii=False)


def _props(**kw: object) -> str:
    return "{" + ", ".join(f"{k}: {_q(v)}" for k, v in kw.items() if v is not None) + "}"


def _node(kind: str, key: str, ident: object, /, **props: object) -> str:
    """MERGE one node by its key property and set the others."""
    stmt = f"MERGE (n:{kind} {{{key}: {_q(ident)}}})"
    rest = {k: v for k, v in props.items() if v is not None}
    return stmt + (f" SET n += {_props(**rest)};" if rest else ";")


def _link(a: tuple[str, str, object], rel: str, b: tuple[str, str, object]) -> str:
    """MERGE a relationship between two nodes given as (label, key, value)."""
    return (
        f"MATCH (a:{a[0]} {{{a[1]}: {_q(a[2])}}}), (b:{b[0]} {{{b[1]}: {_q(b[2])}}})"
        f" MERGE (a)-[:{rel}]->(b);"
    )


def _value_id(field: str, value: str) -> tuple[str, str, str]:
    return ("Value", "id", f"{field}={value}")


def _field_nodes(onto: Ontology) -> list[str]:
    out = []
    for key, spec in onto.fields.items():
        out.append(
            _node(
                "Field", "key", key, label=spec.label, kind=spec.kind.value, acr=spec.acr_category
            )
        )
        if spec.acr_category:
            out.append(
                _link(
                    ("Standard", "name", onto.standard.rules_version),
                    "SCORES",
                    ("Field", "key", key),
                )
            )
        for v, val in spec.values.items():
            vid = _value_id(key, v)
            out.append(
                _node(
                    "Value",
                    "id",
                    vid[2],
                    value=v,
                    label=val.label,
                    acr_term=val.acr,
                    points=val.points,
                    fna=val.fna or None,
                )
            )
            out.append(_link(("Field", "key", key), "HAS_VALUE", vid))
            for term in val.say:
                out.append(_node("Term", "text", term))
                out.append(_link(("Term", "text", term), "MEANS", vid))
    return out


def _rule_nodes(onto: Ontology) -> list[str]:
    out = []
    for v in onto.scoring.exempt_compositions.values:
        out.append(
            _link(
                _value_id("nodule.composition", v),
                "EXEMPTS_OTHER_CATEGORIES",
                ("TrLevel", "level", "TR1"),
            )
        )
    for inf in onto.inferences:
        out.append(_node("Inference", "id", inf.id, rule=inf.prompt, source=inf.source))
        node = ("Inference", "id", inf.id)
        out += [
            _link(node, "WHEN_PRESENT", ("Field", "key", NODULE_PREFIX + f))
            for f in inf.when_present
        ]
        out += [_link(node, "INFERS", _value_id(NODULE_PREFIX + f, v)) for f, v in inf.set.items()]
    for c in onto.constraints:
        out.append(
            _node("Constraint", "id", c.id, severity=c.severity, source=c.source, message=c.message)
        )
        node = ("Constraint", "id", c.id)
        for f, listed in c.if_.items():
            out += [_link(node, "WHEN", _value_id(NODULE_PREFIX + f, v)) for v in listed]
        for f, rule in c.forbid.items():
            forbidden = (
                [v for v in onto.nodule_values(f) if v not in rule.not_]
                if isinstance(rule, NotIn)
                else list(rule)
            )
            out += [_link(node, "FORBIDS", _value_id(NODULE_PREFIX + f, v)) for v in forbidden]
    return out


def cypher_graph(onto: Ontology) -> str:
    """The ontology as a Neo4j knowledge graph (idempotent MERGE statements)."""
    lines = [
        f"// {GENERATED_NOTE}",
        "// Load: cypher-shell -f data/ontology/generated/tirads.cypher",
        _node("Standard", "name", onto.standard.rules_version, source=onto.standard.source),
    ]
    for t in onto.scoring.tr_levels:
        th = onto.scoring.recommendations_mm[t.level]
        lines.append(
            _node(
                "TrLevel",
                "level",
                t.level,
                name=t.name,
                min_points=t.min_points,
                max_points=t.max_points,
                fna_min_mm=th.fna_min,
                follow_up_min_mm=th.follow_up_min,
                follow_up_schedule=onto.scoring.follow_up_schedule.get(t.level),
            )
        )
    return "\n".join([*lines, *_field_nodes(onto), *_rule_nodes(onto)]) + "\n"
