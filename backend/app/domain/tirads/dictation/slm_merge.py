"""Merge an SLM extraction into the rule-based suggestions.

The rules read the transcript instantly and with exact evidence; the SLM reads the whole
dictation once it ends and is better at noisy ASR text, and at counting nodules. With
``slm_first`` (the app's way) the SLM decides the nodules and their values, size and features
included except a nodule's margin, shape and echogenic foci (``RULES_FIRST``), where a rule value
is kept; the rules fill what it left empty. A value the two read differently keeps the other
reading as the alternative, for the physician to choose (decision, owner, 2026-12-02:
eval/results/2026-12-02-slm-wins-merge.md). Without it the SLM only fills gaps, adding a nodule
only when it reads more of a kind than the rules did. A physician's choice is never touched
(overrides are applied after this merge).

Either way an SLM item that no rule nodule matches becomes a nodule only if it carries a
finding, is not measured like its lobe (a lobe size or volume misread as a nodule) and is not
the same lesion listed twice.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace

from app.domain.common.extraction_result import ExtractionResult
from app.domain.common.text import tokenize
from app.domain.tirads.dictation.denial import Denials, refuted
from app.messages.tirads import FIELD_LABELS, OPTION_LABELS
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
# nodule values the rules keep when both read one: the SLM misses negations the rules know
# ("không thấy phá vỡ vỏ bao", "không cao hơn rộng", "không thấy vôi hóa hay nốt tăng âm") and
# moves foci between nodules, and with them the level; it still fills them when the rules read
# nothing (eval/results/2026-12-02-slm-wins-merge.md)
RULES_FIRST = frozenset({"nodule.margin", "nodule.shape", "nodule.echogenic_foci"})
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


def same_value(a: FieldValue, b: FieldValue) -> bool:
    """Whether two readings agree: dimensions in any order, foci in any order."""
    if isinstance(a, dict) and isinstance(b, dict):
        return sorted(v for v in a.values() if v is not None) == sorted(
            v for v in b.values() if v is not None
        )
    if isinstance(a, list) and isinstance(b, list):
        return set(a) == set(b)
    return a == b


def _other(key: str, value: FieldValue) -> FieldValue:
    """The other reader's value, kept only where it can be chosen as is (not free text)."""
    if isinstance(value, str) and key not in OPTION_LABELS:
        return None
    return value


def _label(key: str, value: FieldValue) -> str:
    options = OPTION_LABELS.get(key, {})
    if value is True or (key == "gland.mobility" and value == "normal"):  # a flag: its name
        return FIELD_LABELS.get(key, key)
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
            "detail": n.location.relation,
            "size": size,
            "volume": n.volume_ml,
            "foci_unspecified": True if n.foci_unspecified else None,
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
            "detail": m.location.relation,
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
        "gland.right_lobe_volume": g.right_lobe_volume_ml,
        "gland.left_lobe_volume": g.left_lobe_volume_ml,
        "gland.isthmus_thickness_mm": g.isthmus_thickness_mm,
        "gland.echotexture": g.echotexture,
        "gland.vascularity": g.vascularity,
        # the form's flag is "normal" when the gland moves on swallowing (as the rules read it)
        "gland.mobility": "normal" if g.moves_on_swallowing else None,
        "lymph.unsided.description": ex.lymph_nodes.unsided_description,
        "comparison": ex.comparison,
        "postop.procedure": ex.postop.procedure,
        "postop.remnant": ex.postop.remnant,
        "postop.bed": ex.postop.bed,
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


def _read_after(lobe: Suggestion) -> tuple[float, ...]:
    """The number read right after the lobe's sizes in the same phrase, if any.

    It is part of the lobe's line ("thùy phải 21 nhân 10 nhân 43 4.7"), not a nodule; an SLM
    that copies it into a nodule size has read the lobe line as a nodule (SYN-128). Nothing is
    computed from it.
    """
    if not isinstance(lobe.value, dict):
        return ()
    sizes = [float(v) for v in lobe.value.values() if isinstance(v, int | float)]
    read = [t.value for t in tokenize(lobe.evidence.quote) if t.value is not None]
    for i in range(len(read) - len(sizes)):
        if sizes and read[i : i + len(sizes)] == sizes:
            return (read[i + len(sizes)],)
    return ()


def _has_finding(item: _Item) -> bool:
    """A nodule the SLM adds must carry a finding, not only a place and a size."""
    if item.non_mass:
        return True  # its kind is the finding
    return any(item.values.get(k) not in (None, []) for k in _VALUE_KEYS)


def _like_lobe(item: _Item, lobe_dims: Mapping[str, tuple[float, ...]]) -> bool:
    """A lobe size read as a nodule: two or more of the lobe's own numbers, unplaced.

    Unplaced means no third of the lobe and no dictated level. A real nodule that shares two
    sizes with its lobe by chance keeps its place or level and is kept.
    """
    if item.values.get("segment") or item.values.get("physician_tirads"):
        return False
    rest = list(lobe_dims.get(item.lobe or "", ()))
    shared = 0
    for d in item.dims:
        hit = next((x for x in rest if abs(x - d) < 0.05), None)
        if hit is not None:
            rest.remove(hit)
            shared += 1
    return shared >= 2


# what tells two lesions of the same lobe and size apart
_DISTINCT_KEYS = ("segment", *_VALUE_KEYS)


def _same_lesion(a: _Item, b: _Item) -> bool:
    """Same kind, lobe and size, and no place or finding that differs between the two."""
    if a.non_mass is not b.non_mass or a.lobe != b.lobe or not a.dims or a.dims != b.dims:
        return False
    for key in _DISTINCT_KEYS:
        x, y = a.values.get(key), b.values.get(key)
        if x not in (None, []) and y not in (None, []) and x != y:
            return False
    return True


def _addable(
    slm: list[_Item], pairs: Mapping[int, int], lobe_dims: Mapping[str, tuple[float, ...]]
) -> list[int]:
    """Unpaired SLM items that may become new nodules, in reading order, each lesion once.

    An item counts as listed already only against items that are nodules: one paired with a
    rule nodule or one accepted here; an item turned away never hides a later valid one.
    """
    kept = [slm[i] for i in pairs]
    out: list[int] = []
    for i, item in enumerate(slm):
        if i in pairs or not _has_finding(item) or _like_lobe(item, lobe_dims):
            continue
        if any(_same_lesion(item, k) for k in kept):
            continue  # the same lesion listed twice
        kept.append(item)
        out.append(i)
    return out


def match_nodules(
    rules: Mapping[int, _Item],
    slm: list[_Item],
    lobe_dims: Mapping[str, tuple[float, ...]] | None = None,
) -> tuple[dict[int, int], list[int]]:
    """SLM item index -> rule nodule id, and the SLM items to add as new nodules.

    ``lobe_dims`` holds each lobe's measured size (sorted), so a lobe size the SLM misread as a
    nodule is not added.
    """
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
    addable = _addable(slm, pairs, lobe_dims or {})
    for non_mass in (False, True):
        extra = sum(it.non_mass is non_mass for it in slm) - sum(
            it.non_mass is non_mass for it in rules.values()
        )
        left = [i for i in addable if slm[i].non_mass is non_mass]
        new.extend(left[: max(0, extra)])
    return pairs, sorted(new)


def _foci_of(
    rules: ExtractionResult, rule_items: Mapping[int, _Item], rid: int, item: _Item
) -> Suggestion | None:
    """Use a denial only if the paired nodule is the unique match for side and size."""
    foci = rules.suggestions.get(f"nodules.{rid}.echogenic_foci")
    if foci is None or foci.value != ["none"]:
        return None
    possible = [
        nid
        for nid, other in rule_items.items()
        if other.non_mass is item.non_mass
        and (not other.lobe or not item.lobe or other.lobe == item.lobe)
        and (not other.dims or not item.dims or other.dims == item.dims)
    ]
    return foci if possible == [rid] else None


def merge_slm(
    rules: ExtractionResult,
    ex: TiradsExtraction,
    source: SlmSource,
    *,
    slm_first: bool = True,
    sole: bool = False,
    denials: Denials | None = None,
) -> tuple[ExtractionResult, int]:
    """Rule suggestions merged with the SLM's answer, and how many values the SLM set.

    ``slm_first`` (the app's way): the SLM decides which nodules there are, their order and their
    values, except a nodule's margin, shape and echogenic foci (``RULES_FIRST``), where a rule
    value is kept; the rules fill whatever it left empty, and the reading not shown is kept as the
    alternative. A
    nodule both read keeps the rules' anchor, so a physician's choice on it stays with it; a
    nodule only the SLM read is compared with no rule nodule. Otherwise the SLM only fills the
    rules' gaps.

    ``sole`` (the cloud pipeline, ADR 0011): every value is the SLM's, RULES_FIRST included, and
    the rules fill nothing; they only lend their anchors and the words they quote.

    A value the dictation denies (``denial.refuted``) is left out and kept in ``denied`` with the
    words that deny it. ``denials``: what ``denied_words`` found in the dictation. Where a rule
    value is kept anyway (``RULES_FIRST`` without ``sole``) the LLM's stays its alternative.
    """
    out: dict[str, Suggestion] = {} if slm_first else dict(rules.suggestions)
    denied: dict[str, Suggestion] = {}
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

    def put(
        path: str,
        key: str,
        value: FieldValue,
        rule: Suggestion | None,
        foci: Suggestion | None = None,
    ) -> None:
        """Set the SLM's value unless the dictation denies it.

        ``rule`` is what the rules read for the same field, if anything; ``foci`` what they read
        as the echogenic foci of the same nodule.
        """
        nonlocal filled
        if value is None or value == [] or path in out:
            return
        rules_win = rule is not None and key in RULES_FIRST and not sole
        if not rules_win and (hit := refuted(key, value, foci, denials or {})):
            heard = {"quote": hit.words, "phrase": hit.words}
            denied[path] = Suggestion(
                value=hit.value,
                evidence=evidence(_label(key, hit.value)).model_copy(update=heard),
            )
            gone = hit.value if isinstance(hit.value, list) else []
            value = [v for v in value if v not in gone] if isinstance(value, list) else None
            if not value:
                return
        # a value both read keeps the rules' evidence, which quotes the words heard (and the
        # order the dimensions were dictated in)
        if rule is not None and same_value(rule.value, value):
            out[path] = rule
        elif rule is not None and key in RULES_FIRST and not sole:
            out[path] = rule.model_copy(update={"alternative": _other(key, value)})
        else:
            # as sole source the rules' reading is not offered: the SLM's value is the draft's
            other = _other(key, rule.value) if rule is not None and not sole else None
            out[path] = Suggestion(
                value=value, evidence=evidence(_label(key, value)), alternative=other
            )
        filled += 1

    for path, value in _slm_flat(ex).items():
        key = _lymph_key(path) if path.startswith("lymph.") else path
        put(path, key, value, rules.suggestions.get(path))

    def new_nodule(i: int) -> tuple[str, Evidence]:
        # an SLM answer belongs to one exact transcript (it is dropped once the transcript
        # changes), so its own position in that answer is a sufficient identity
        return f"slm:{source.segment_id}:{i}", evidence(FIELD_LABELS["nodule.kind"])

    slm = _slm_items(ex)
    lobe_dims: dict[str, tuple[float, ...]] = {}
    for side in ("right", "left"):  # the lobe sizes: the rules', else the SLM's
        path = f"gland.{side}_lobe"
        lobe = rules.suggestions.get(path) or out.get(path)
        if lobe is not None and (dims := _sorted_dims(lobe.value)):
            lobe_dims[side] = (*dims, *_read_after(lobe))
    rule_items = _rule_items(rules)
    pairs, new = match_nodules(rule_items, slm, lobe_dims)
    paired_foci = {i: _foci_of(rules, rule_items, rid, slm[i]) for i, rid in pairs.items()}
    if slm_first:
        keep = set(pairs) | set(_addable(slm, pairs, lobe_dims))
        merged = _slm_first(rules, slm, pairs, keep, out, put, new_nodule, paired_foci, sole)
        return replace(merged, denied=denied), filled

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
            path = f"nodules.{nid}.{key}"  # a paired nodule keeps its rule id here
            put(path, f"nodule.{key}", value, rules.suggestions.get(path), paired_foci[i])
    return ExtractionResult(
        suggestions=out,
        nodule_ids=ids,
        nodule_evidence=nodule_evidence,
        nodule_anchors=anchors,
        denied=denied,
    ), filled


def _slm_first(
    rules: ExtractionResult,
    slm: list[_Item],
    pairs: dict[int, int],
    keep: set[int],
    out: dict[str, Suggestion],
    put: Callable[[str, str, FieldValue, Suggestion | None, Suggestion | None], None],
    new_nodule: Callable[[int], tuple[str, Evidence]],
    paired_foci: Mapping[int, Suggestion | None],
    sole: bool = False,
) -> ExtractionResult:
    """The SLM's nodules in ``keep``, in its order; a pair keeps the rules' anchor, fills gaps."""
    ids: list[int] = []
    nodule_evidence: dict[int, Evidence] = {}
    anchors: dict[int, str] = {}
    for i, item in enumerate(slm):
        if i not in keep:
            continue  # not a nodule: see _addable
        nid = len(ids) + 1
        ids.append(nid)
        rid = pairs.get(i)
        for key, value in item.values.items():
            # a nodule only the SLM read has no rule reading, whatever its number
            rule = rules.suggestions.get(f"nodules.{rid}.{key}") if rid is not None else None
            put(f"nodules.{nid}.{key}", f"nodule.{key}", value, rule, paired_foci.get(i))
        if rid is None or rid not in rules.nodule_anchors:
            anchors[nid], nodule_evidence[nid] = new_nodule(i)
        else:
            anchors[nid], nodule_evidence[nid] = (
                rules.nodule_anchors[rid],
                rules.nodule_evidence.get(rid) or new_nodule(i)[1],
            )
        if rid is None or sole:
            continue
        prefix = f"nodules.{rid}."
        for path, sug in rules.suggestions.items():
            if path.startswith(prefix):
                out.setdefault(f"nodules.{nid}.{path[len(prefix) :]}", sug)
    for path, sug in rules.suggestions.items():
        if not sole and not path.startswith("nodules."):
            out.setdefault(path, sug)
    return ExtractionResult(
        suggestions=out, nodule_ids=ids, nodule_evidence=nodule_evidence, nodule_anchors=anchors
    )


def _lymph_key(path: str) -> str:
    return "lymph.status" if path.endswith(".status") else "lymph.description"
