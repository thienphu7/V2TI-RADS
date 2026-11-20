"""Merge an SLM extraction into the rule-based suggestions.

The rules read the transcript instantly and with exact evidence; the SLM reads the whole
dictation once it ends and is better at noisy ASR text, and at counting nodules. With
``slm_first`` (the app's way) the SLM decides the nodules and most values, the rules keep a
nodule's features and size when they read them, and fill what the SLM left empty; without it
the SLM only fills gaps, adding a nodule only when it reads more of a kind than the rules did. A
physician's choice is never touched (overrides are applied after this merge).
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from app.domain.dictation.extraction import ExtractionResult
from app.messages.vi import FIELD_LABELS, OPTION_LABELS
from app.schemas.extraction import NoduleSize, TiradsExtraction
from app.schemas.findings import Evidence, FieldValue, Suggestion

_VALUE_KEYS = (
    "composition",
    "predominant",
    "echogenicity",
    "shape",
    "margin",
    "definition",
    "echogenic_foci",
    "physician_tirads",
)
# nodule values the rules keep when both read one: on ASR text the rules read these more
# often right (eval/results/2026-11-19-merge-policy.md); the SLM still fills them when empty
RULES_FIRST = frozenset(
    f"nodule.{k}"
    for k in ("composition", "echogenicity", "shape", "margin", "echogenic_foci", "size")
)
# sizes within this many mm in total are taken as the same nodule
_SAME_SIZE_MM = 3.0


@dataclass(frozen=True)
class SlmSource:
    """Which model answered and the transcript line its evidence points at."""

    model: str
    segment_id: str
    at: str | None = None


@dataclass
class _Item:
    """One nodule or non-mass lesion as either source read it."""

    non_mass: bool
    lobe: str | None
    dims: tuple[float, ...]
    values: dict[str, FieldValue] = field(default_factory=dict)


def _dims(size: NoduleSize | object) -> dict[str, float | None] | None:
    values = {k: getattr(size, k, None) for k in ("length_mm", "width_mm", "ap_mm")}
    return values if any(v is not None for v in values.values()) else None


def _sorted_dims(value: FieldValue) -> tuple[float, ...]:
    if not isinstance(value, dict):
        return ()
    return tuple(sorted(float(v) for v in value.values() if isinstance(v, int | float)))


def _label(key: str, value: FieldValue) -> str:
    options = OPTION_LABELS.get(key, {})
    if isinstance(value, list):
        return ", ".join(options.get(v, v) for v in value)
    if isinstance(value, dict):
        return " x ".join(f"{v:g}" for v in value.values() if v is not None) + " mm"
    if isinstance(value, str):
        return options.get(value, value[:60])
    return str(value)


def _slm_items(ex: TiradsExtraction) -> list[_Item]:
    items: list[_Item] = []
    for n in ex.nodules:
        size = _dims(n.size)
        values: dict[str, FieldValue] = {
            "lobe": n.location.lobe,
            "segment": n.location.segment,
            "size": size,
            "other_description": n.other_description,
        }
        for key in _VALUE_KEYS:
            v = getattr(n, key).value
            values[key] = list(v) if isinstance(v, list) else v
        items.append(_Item(False, n.location.lobe, _sorted_dims(size), values))
    for m in ex.non_mass_lesions:
        size = _dims(m.size)
        values = {
            "kind": m.kind,
            "lobe": m.location.lobe,
            "segment": m.location.segment,
            "size": size,
            "margin": m.margin.value,
            "definition": m.definition.value,
        }
        items.append(_Item(True, m.location.lobe, _sorted_dims(size), values))
    return items


def _slm_flat(ex: TiradsExtraction) -> dict[str, FieldValue]:
    g = ex.gland
    out: dict[str, FieldValue] = {
        "gland.right_lobe": _dims(g.right_lobe),
        "gland.left_lobe": _dims(g.left_lobe),
        "gland.isthmus_thickness_mm": g.isthmus_thickness_mm,
        "gland.echotexture": g.echotexture,
        "gland.vascularity": g.vascularity,
        "lymph.unsided.description": ex.lymph_nodes.unsided_description,
        "impression": ex.physician_impression,
    }
    for side in ("right", "left"):
        s = getattr(ex.lymph_nodes, side)
        out[f"lymph.{side}.status"] = s.impression
        out[f"lymph.{side}.description"] = s.description
    return out


def _rule_items(rules: ExtractionResult) -> dict[int, _Item]:
    def value(nid: int, key: str) -> FieldValue:
        sug = rules.suggestions.get(f"nodules.{nid}.{key}")
        return sug.value if sug else None

    out: dict[int, _Item] = {}
    for nid in rules.nodule_ids:
        kind = value(nid, "kind")
        lobe = value(nid, "lobe")
        out[nid] = _Item(
            non_mass=kind not in (None, "nodule"),
            lobe=lobe if isinstance(lobe, str) else None,
            dims=_sorted_dims(value(nid, "size")),
        )
    return out


def _distance(a: _Item, b: _Item) -> float:
    if a.dims and b.dims and len(a.dims) == len(b.dims):
        return sum(abs(x - y) for x, y in zip(a.dims, b.dims, strict=True))
    return _SAME_SIZE_MM  # unknown size: neither ruled in nor out by size


def _pair(
    slm: list[tuple[int, _Item]], rules: list[tuple[int, _Item]], taken: set[int]
) -> dict[int, int]:
    """Pair SLM items with free rule nodules: same size first, then dictation order."""
    out: dict[int, int] = {}
    for si, item in slm:
        free = [(rid, r) for rid, r in rules if rid not in taken]
        if not free:
            break
        rid, best = min(free, key=lambda fr: (_distance(item, fr[1]), fr[0]))
        if _distance(item, best) <= _SAME_SIZE_MM:
            out[si] = rid
            taken.add(rid)
    return out


def match_nodules(rules: Mapping[int, _Item], slm: list[_Item]) -> tuple[dict[int, int], list[int]]:
    """SLM item index -> rule nodule id, and the SLM items to add as new nodules."""
    pairs: dict[int, int] = {}
    taken: set[int] = set()
    for non_mass in (False, True):
        s_items = [(i, it) for i, it in enumerate(slm) if it.non_mass is non_mass]
        r_items = [(rid, it) for rid, it in sorted(rules.items()) if it.non_mass is non_mass]
        # same lobe first, then a side left unknown by either reader
        lobes = {it.lobe for _, it in s_items} | {it.lobe for _, it in r_items}
        for lobe in sorted(lobes, key=str):
            s_lobe = [(i, it) for i, it in s_items if it.lobe == lobe and i not in pairs]
            r_lobe = [(rid, it) for rid, it in r_items if it.lobe == lobe]
            if len(s_lobe) == len([r for r in r_lobe if r[0] not in taken]):
                free = [rid for rid, _ in r_lobe if rid not in taken]
                for (si, _), rid in zip(s_lobe, free, strict=True):  # same count: dictation order
                    pairs[si] = rid
                    taken.add(rid)
            else:
                pairs.update(_pair(s_lobe, r_lobe, taken))
        left_s = [(i, it) for i, it in s_items if i not in pairs]
        left_r = [(rid, it) for rid, it in r_items if rid not in taken]
        unsided = [(i, it) for i, it in left_s if it.lobe is None]
        sided = [(i, it) for i, it in left_s if it.lobe is not None]
        pairs.update(_pair(unsided, left_r, taken))
        pairs.update(_pair(sided, [(rid, r) for rid, r in left_r if r.lobe is None], taken))
    new: list[int] = []
    for non_mass in (False, True):
        extra = sum(it.non_mass is non_mass for it in slm) - sum(
            it.non_mass is non_mass for it in rules.values()
        )
        left = [i for i, it in enumerate(slm) if it.non_mass is non_mass and i not in pairs]
        new.extend(left[: max(0, extra)])
    return pairs, sorted(new)


def merge_slm(
    rules: ExtractionResult, ex: TiradsExtraction, source: SlmSource, *, slm_first: bool = True
) -> tuple[ExtractionResult, int]:
    """Rule suggestions merged with the SLM's answer, and how many values the SLM set.

    ``slm_first`` (the app's way): the SLM decides which nodules there are and their order, and
    its values replace the rules', except a nodule's features and size (``RULES_FIRST``), where a
    rule value is kept; the rules fill whatever it left empty. A nodule both read keeps the
    rules' anchor, so a physician's choice on it stays with it. Otherwise the SLM only fills the
    rules' gaps.
    """
    out: dict[str, Suggestion] = {} if slm_first else dict(rules.suggestions)
    filled = 0

    def evidence(label: str) -> Evidence:
        return Evidence(
            segment_id=source.segment_id,
            quote="",
            phrase="",
            rule=f"slm:{source.model}",
            rule_label=f"AI {source.model} → {label}",
            at=source.at,
            source="slm",
        )

    def put(path: str, key: str, value: FieldValue, rule_path: str | None = None) -> None:
        nonlocal filled
        if value is None or value == [] or path in out:
            return
        rule = rules.suggestions.get(rule_path or path)
        # the same value keeps the rules' evidence, which quotes the words heard
        if rule is not None and (rule.value == value or key in RULES_FIRST):
            out[path] = rule
        else:
            out[path] = Suggestion(value=value, evidence=evidence(_label(key, value)))
        filled += 1

    for path, value in _slm_flat(ex).items():
        key = path if path.startswith("gland.") or path == "impression" else _lymph_key(path)
        put(path, key, value)

    def new_nodule(i: int) -> tuple[str, Evidence]:
        # an SLM answer belongs to one exact transcript (it is dropped once the transcript
        # changes), so its own position in that answer is a sufficient identity
        return f"slm:{source.segment_id}:{i}", evidence(FIELD_LABELS["nodule.kind"])

    slm = _slm_items(ex)
    pairs, new = match_nodules(_rule_items(rules), slm)
    if slm_first:
        return _slm_first(rules, slm, pairs, out, put, new_nodule), filled

    ids = list(rules.nodule_ids)
    nodule_evidence = dict(rules.nodule_evidence)
    anchors = dict(rules.nodule_anchors)
    for i in new:
        nid = max(ids, default=0) + 1
        ids.append(nid)
        anchors[nid], nodule_evidence[nid] = new_nodule(i)
        pairs[i] = nid
    for i, nid in sorted(pairs.items(), key=lambda p: p[1]):
        for key, value in slm[i].values.items():
            put(f"nodules.{nid}.{key}", f"nodule.{key}", value)
    return ExtractionResult(
        suggestions=out, nodule_ids=ids, nodule_evidence=nodule_evidence, nodule_anchors=anchors
    ), filled


def _slm_first(
    rules: ExtractionResult,
    slm: list[_Item],
    pairs: dict[int, int],
    out: dict[str, Suggestion],
    put: Callable[[str, str, FieldValue, str | None], None],
    new_nodule: Callable[[int], tuple[str, Evidence]],
) -> ExtractionResult:
    """The SLM's nodules in its own order; a pair keeps the rules' anchor and fills gaps."""
    ids: list[int] = []
    nodule_evidence: dict[int, Evidence] = {}
    anchors: dict[int, str] = {}
    for i, item in enumerate(slm):
        nid = i + 1
        ids.append(nid)
        rid = pairs.get(i)
        for key, value in item.values.items():
            rule_path = f"nodules.{rid}.{key}" if rid is not None else None
            put(f"nodules.{nid}.{key}", f"nodule.{key}", value, rule_path)
        if rid is None or rid not in rules.nodule_anchors:
            anchors[nid], nodule_evidence[nid] = new_nodule(i)
        else:
            anchors[nid], nodule_evidence[nid] = (
                rules.nodule_anchors[rid],
                rules.nodule_evidence.get(rid) or new_nodule(i)[1],
            )
        if rid is None:
            continue
        prefix = f"nodules.{rid}."
        for path, sug in rules.suggestions.items():
            if path.startswith(prefix):
                out.setdefault(f"nodules.{nid}.{path[len(prefix) :]}", sug)
    for path, sug in rules.suggestions.items():
        if not path.startswith("nodules."):
            out.setdefault(path, sug)
    return ExtractionResult(
        suggestions=out, nodule_ids=ids, nodule_evidence=nodule_evidence, nodule_anchors=anchors
    )


def _lymph_key(path: str) -> str:
    return "lymph.status" if path.endswith(".status") else "lymph.description"
