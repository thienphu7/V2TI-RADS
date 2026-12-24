"""Rule-based extraction of findings from the final transcript.

The whole transcript is re-read after every change, so corrections ("bờ đều à không bờ không
đều") and edited segments are handled by "last mention wins". Each suggestion carries the
transcript span and lexicon rule that produced it. An SLM extractor can replace this module
as long as it returns the same ``ExtractionResult``.
"""

import bisect
import hashlib
import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from app.domain.common.text import format_number, rejoin_split_numbers, tokenize
from app.domain.tirads.dictation.lexicon import COMPILED, CompiledRule, EventKind, Rule
from app.forms.tirads import get_ontology
from app.messages.vi import EVIDENCE, FIELD_LABELS, NODULE_LABEL, OPTION_LABELS
from app.schemas.findings import Evidence, FieldValue, Suggestion

_ROMAN = {1: "I", 2: "II", 3: "III", 4: "IV", 5: "V", 6: "VI", 7: "VII"}
_NUM_REF = re.compile(r"#(\d+)")
# lymph impression cues from the ontology, most specific first
_NODE_CUES: list[tuple[str, re.Pattern[str]]] = [
    (value, re.compile("|".join(spec.cues)))
    for value, spec in sorted(
        get_ontology().field("lymph.status").values.items(),
        key=lambda item: item[1].cue_priority or 0,
    )
    if spec.cues
]
_SIDE_WORD = re.compile(r"\b(phải|trái)\b")
_UNIT_CM = {"cm", "xen ti mét", "phân"}
_HYPO_WORDS = {"rất giảm âm", "giảm âm"}
_VASCULARITY = {"bình thường": "normal", "tăng": "increased", "tăng mạnh": "markedly_increased"}
_SEGMENTS = {"trên": "upper", "giữa": "middle", "dưới": "lower"}
_SIDES = {"phải": "right", "trái": "left"}
# "không có vi vôi hóa" / "không thấy nốt tăng âm": rules out punctate foci only
_NO_MICRO = re.compile(r"\bvi \w+ hóa\b|\b(?:nốt|chấm) tăng âm\b")
# values a nodule carries from its location alone, before any feature is dictated
_LOCATION_KEYS = {"lobe", "segment", "detail"}
# A later segment containing these is new findings, not more conclusion text.
_BODY_KINDS = {
    EventKind.FOCI,
    EventKind.SHAPE,
    EventKind.MARGIN,
    EventKind.BOUNDARY,
    EventKind.NUMBERS,
    EventKind.VOLUME,
    EventKind.LYMPH_NORMAL,
    EventKind.VASCULARITY,
    EventKind.MOBILITY,
    EventKind.SEGMENT,
    EventKind.POSTOP,
    EventKind.POSTOP_REMNANT,
}
# a spoken self-correction between two sizes: "12.4 à không 14.2 nhân 11.6", "10.8 khoan nói
# đúng bờ ngoài là 11.2 nhân 13.6" (manual test, 2026-12-02). A plain "không" is a negation.
_SIZE_FIX = re.compile(
    r"(?<![^\s|])(?:(?:à|a|á) (?:không|nhầm)|nhầm|nói lại|nói đúng|đo lại|sửa lại|xin lỗi)"
    r"(?![^\s|])"
)


@dataclass(frozen=True)
class SegmentInput:
    """One final transcript segment."""

    id: str
    text: str
    at: str | None = None


@dataclass(frozen=True)
class ExtractionResult:
    """Suggestions keyed by field path, plus the nodules that were mentioned."""

    suggestions: dict[str, Suggestion]
    nodule_ids: list[int]
    nodule_evidence: dict[int, Evidence]
    # nodule id -> identity that survives renumbering (see nodule_anchors)
    nodule_anchors: dict[int, str] = field(default_factory=dict)


@dataclass(frozen=True)
class _Event:
    start: int
    end: int
    rule: Rule
    match: re.Match[str]


@dataclass
class _Nodule:
    id: int
    evidence: Evidence
    values: dict[str, Suggestion] = field(default_factory=dict)
    lobe_explicit: bool = False
    # a nodule word ("có nhân", "nốt ...") was said for it; False when features after a new
    # location opened it, so the next nodule word names this one instead of opening another
    named: bool = False
    # opened by words that say it is another nodule ("nhân thứ 2", "một nhân khác", "thêm")
    said_another: bool = False
    # opened by a count of several ("có hai nhân") and not named since: "nhân số 1" names it
    counted: bool = False


class _Stream:
    """Transcript segments joined into one canonical string with number references."""

    def __init__(self, segments: Sequence[SegmentInput]) -> None:
        self.segments = list(segments)
        self.numbers: list[float] = []
        self.approx: set[int] = set()  # numbers read through a guess (text.Token.approx)
        parts: list[str] = []
        self.starts: list[int] = []
        pos = 0
        texts = rejoin_split_numbers([seg.text for seg in self.segments])
        token_lists = [tokenize(text) for text in texts]
        for tokens in token_lists:
            words = []
            for tok in tokens:
                if tok.value is None:
                    words.append(tok.text)
                else:
                    if tok.approx:
                        self.approx.add(len(self.numbers))
                    words.append(f"#{len(self.numbers)}")
                    self.numbers.append(tok.value)
            text = " ".join(words)
            self.starts.append(pos)
            parts.append(text)
            pos += len(text) + 3  # " | "
        self.text = " | ".join(parts)

    def segment_index(self, pos: int) -> int:
        return max(0, bisect.bisect_right(self.starts, pos) - 1)

    def segment_at(self, pos: int) -> SegmentInput:
        return self.segments[self.segment_index(pos)]

    def number(self, ref: str) -> float:
        return self.numbers[int(ref.lstrip("#"))]

    def render(self, start: int, end: int) -> str:
        """Readable text for a span: numbers restored, "nhân" between numbers as "x"."""
        span = _NUM_REF.sub(
            lambda m: format_number(self.numbers[int(m.group(1))]), self.text[start:end]
        )
        span = re.sub(r"\s*\|\s*", ", ", span).replace("_", " ")
        span = re.sub(r"(?<=\d) nhân (?=\d)", " x ", span)
        span = re.sub(
            r"\bnhóm (\d)\b", lambda m: f"nhóm {_ROMAN.get(int(m.group(1)), m.group(1))}", span
        )
        span = re.sub(
            r"\bnhóm (vii|vi|iv|v|iii|ii|i)\b", lambda m: f"nhóm {m.group(1).upper()}", span
        )
        return span.strip(" ,")


def _is_level(stream: _Stream, match: re.Match[str]) -> bool:
    """Every number a TI-RADS phrase captured is a whole level 1-5 ("tê 4.2" is "KT 4.2")."""
    values = [stream.number(ref) for ref in match.groups() if ref]
    return all(v.is_integer() and 1 <= v <= 5 for v in values)


def _match_events(stream: _Stream, extra_rules: Sequence[CompiledRule] = ()) -> list[_Event]:
    # extra (voice profile) rules come last: on an equal span the standard rule wins (stable sort)
    found = [
        _Event(m.start(), m.end(), rule, m)
        for rule, pattern in [*COMPILED, *extra_rules]
        for m in pattern.finditer(stream.text)
        if m.end() > m.start() and (rule.kind != EventKind.TIRADS or _is_level(stream, m))
    ]
    found.sort(key=lambda e: (e.start, -(e.end - e.start)))
    events: list[_Event] = []
    last_end = -1
    for ev in found:
        if ev.start >= last_end:
            events.append(ev)
            last_end = ev.end
    return events


def _option_label(field_key: str, value: str) -> str:
    return OPTION_LABELS.get(field_key, {}).get(value, value)


class _Machine:
    """Walks matched phrases in order, tracking which lobe / nodule / section is current."""

    def __init__(self, stream: _Stream, body_segments: set[int]) -> None:
        self.s = stream
        self.body_segments = body_segments
        self.conclusion_segment = -1
        self.out: dict[str, Suggestion] = {}
        self.nodules: list[_Nodule] = []
        self.cur: _Nodule | None = None
        self.lobe: str | None = None
        self.pending: dict[str, Suggestion] = {}
        self.mode = "body"
        self.mode_start = 0
        self.lymph_side: str | None = None
        self.impression: list[str] = []
        # the phrase that set the current nodule's size, while nothing else was said after it
        self.size_event: _Event | None = None
        self._span_event: _Event | None = None
        self.lobe_suggestion: Suggestion | None = None
        self.fresh_location = False  # a lobe / segment was named since the last nodule
        # the lymph nodes were the last thing described: a feature with no nodule named since
        # belongs to them, not to the last nodule
        self.after_lymph = False

    # -- helpers ---------------------------------------------------------------
    def evidence(self, ev: _Event, label: str, approx: bool = False) -> Evidence:
        seg = self.s.segment_at(ev.start)
        phrase = self.s.render(ev.start, ev.end)
        return Evidence(
            segment_id=seg.id,
            quote=seg.text,
            phrase=phrase,
            rule=ev.rule.id,
            rule_label=f"“{phrase}” → {label}",
            fuzzy=ev.rule.fuzzy or approx,
            at=seg.at,
        )

    def suggest(
        self, ev: _Event, value: FieldValue, label: str, approx: bool = False
    ) -> Suggestion:
        return Suggestion(value=value, evidence=self.evidence(ev, label, approx))

    def close_nodule(self) -> None:
        if self.cur is not None:
            self.nodules.append(self.cur)
            self.cur = None

    def new_nodule(self, ev: _Event, named: bool = False) -> _Nodule:
        self.close_nodule()
        nid = len(self.nodules) + 1
        nodule = _Nodule(
            id=nid, evidence=self.evidence(ev, NODULE_LABEL.format(index=nid)), named=named
        )
        if self.lobe_suggestion is not None:
            nodule.values["lobe"] = self.lobe_suggestion  # evidence is the "thùy ..." phrase
        nodule.values.update(self.pending)
        self.pending = {}
        self.fresh_location = False
        self.after_lymph = False
        self.cur = nodule
        return nodule

    def end_mode(self, pos: int) -> None:
        ev = self._span_event
        if ev is None or self.mode == "body":
            self.mode = "body"
            return
        if self.mode == "lymph":
            text = self.s.render(self.mode_start, pos)
            text = re.sub(r"^hạch(?: cổ)?(?: (?:bên )?(?:phải|trái))?\s*", "", text).strip(" ,")
            side = self.lymph_side or "unsided"
            if text:
                self.out[f"lymph.{side}.description"] = self.suggest(
                    ev, text, EVIDENCE["lymph_description"]
                )
                status = _lymph_impression(text)
                if side != "unsided" and status is not None:
                    self.out[f"lymph.{side}.status"] = self.suggest(
                        ev, status, _option_label("lymph.status", status)
                    )
        elif self.mode in ("comparison", "postop_bed"):
            text = self.s.render(self.mode_start, pos)
            key = "comparison" if self.mode == "comparison" else "postop.bed"
            if text:
                self.out[key] = self.suggest(ev, text, FIELD_LABELS[key])
        elif self.mode == "conclusion":
            text = self.s.render(self.mode_start, pos)
            if text:
                self.impression.append(text)
                self.lymph_conclusion(ev, text)
        self.mode = "body"

    def lymph_conclusion(self, ev: _Event, text: str) -> None:
        """Read the node impression from a dictated conclusion line.

        "hạch nhóm IV bên phải cần phân biệt ..." is the physician's own impression, so it sets
        that side's status over any guess from the description.
        """
        for part in re.split(r"[,;.]|(?=\bhạch(?: cổ)? (?:nhóm|bên|phải|trái)\b)", text):
            if "hạch" not in part:
                continue
            side = _SIDES.get(m.group(1)) if (m := _SIDE_WORD.search(part)) else None
            status = _lymph_impression(part)
            if side is not None and status is not None:
                self.out[f"lymph.{side}.status"] = self.suggest(
                    ev, status, _option_label("lymph.status", status)
                )

    def start_mode(self, mode: str, ev: _Event, start: int, close: bool = True) -> None:
        self.end_mode(ev.start)
        if close:
            self.close_nodule()
        self.mode = mode
        self.mode_start = start
        self._span_event = ev

    # -- dispatch --------------------------------------------------------------
    def handle(self, ev: _Event) -> None:
        kind = ev.rule.kind
        if kind is not EventKind.NUMBERS:
            self.size_event = None  # a size is only corrected right after it was said
        if self.mode == "conclusion":
            seg = self.s.segment_index(ev.start)
            if seg != self.conclusion_segment and seg in self.body_segments:
                self.end_mode(self.s.starts[seg])  # findings dictated after the conclusion
            elif kind is EventKind.LYMPH_NORMAL:
                self.set_lymph_normal(ev)  # "không thấy hạch ..." in the conclusion still counts
                return
            else:
                return  # the conclusion is kept as the physician's own words
        handler = getattr(self, f"on_{kind.value}", None)
        if handler is not None:
            handler(ev)

    def on_lobe(self, ev: _Event) -> None:
        self.enter_lobe(ev, ev.rule.value or "")

    def enter_lobe(self, ev: _Event, value: str) -> None:
        if self.mode != "body":
            self.end_mode(ev.start)
        label = _option_label("nodule.lobe", value)
        if self.cur is not None and "lobe" not in self.cur.values and "size" not in self.cur.values:
            self.cur.values["lobe"] = self.suggest(ev, value, label)
            self.cur.lobe_explicit = True
            return
        self.close_nodule()
        self.lobe = value
        self.lobe_suggestion = self.suggest(ev, value, label)
        self.pending = {}
        self.fresh_location = True
        self.after_lymph = False

    def on_segment(self, ev: _Event) -> None:
        if self.mode != "body":
            self.end_mode(ev.start)
        word = ev.match.group(1) if ev.match.lastindex else ""
        value = ev.rule.value or _SEGMENTS.get(word, "")
        if not value:
            return
        sug = self.suggest(ev, value, _option_label("nodule.segment", value))
        if (
            self.cur is not None
            and "segment" not in self.cur.values
            and "size" not in self.cur.values
        ):
            self.cur.values["segment"] = sug
        else:
            self.close_nodule()
            self.pending["segment"] = sug
            self.fresh_location = True
            self.after_lymph = False

    def on_detail(self, ev: _Event) -> None:
        text = ev.match.group(1)
        sug = self.suggest(ev, text, text)
        if self.cur is not None and "size" not in self.cur.values:
            self.cur.values["detail"] = sug
        else:
            self.pending["detail"] = sug

    def on_non_mass(self, ev: _Event) -> None:
        if self.mode != "body":
            self.end_mode(ev.start)
        value = ev.rule.value or ""
        nodule = self.new_nodule(ev, named=True)
        nodule.values["kind"] = self.suggest(ev, value, _option_label("nodule.kind", value))

    def on_nodule(self, ev: _Event) -> None:
        if self.mode != "body":
            self.end_mode(ev.start)
        nodule = self.mentioned_nodule(ev)
        if ev.match.group(1) == "nang" and "composition" not in nodule.values:
            nodule.values["composition"] = self.suggest(
                ev, "cystic", _option_label("nodule.composition", "cystic")
            )

    def mentioned_nodule(self, ev: _Event) -> _Nodule:
        """Nodule a nodule word names: the one being described, or a new one.

        A new location ("thùy trái ...") always starts a new nodule. Otherwise the word names
        the nodule being described unless it says it is another one; see _is_another_nodule.
        """
        if not self.fresh_location:
            current = self.cur or (self.nodules[-1] if self.nodules else None)
            if current is not None and not self._is_another_nodule(ev, current):
                if self.cur is None:
                    self.cur = self.nodules.pop()
                current.named = True
                current.counted = False
                self.after_lymph = False
                return current
        nodule = self.new_nodule(ev, named=True)
        nodule.said_another = self._says_another(ev)
        nodule.counted = self._counts_several(ev)
        return nodule

    def _counts_several(self, ev: _Event) -> bool:
        """Whether the nodule word comes with a count of two or more: "có hai nhân"."""
        m = re.match(r"(?:có|thấy|xuất hiện) (#\d+) ", ev.match.group(0))
        return m is not None and self.s.number(m.group(1)) >= 2

    def _says_another(self, ev: _Event) -> bool:
        """Whether the nodule word itself says another nodule: an ordinal, "khác", "thêm"."""
        before = self.s.text[max(0, ev.start - 16) : ev.start]
        return bool(
            re.search(r"\b(?:thứ|số|khác)\b", ev.match.group(0))
            or re.search(r"\bthêm(?: #\d+)?\s*$", before)
        )

    def _names_first(self, ev: _Event) -> bool:
        """Whether the nodule word is the first ordinal: "nhân thứ nhất", "nhân số 1"."""
        m = re.search(r"\b(?:thứ|số) (nhất|#\d+)$", ev.match.group(0))
        return m is not None and (m.group(1) == "nhất" or self.s.number(m.group(1)) == 1)

    def _is_another_nodule(self, ev: _Event, current: _Nodule) -> bool:
        """Whether a nodule word, with no new location, starts a nodule other than current.

        Yes for an ordinal ("nhân thứ 2"), "khác" / "thêm" ("một nhân khác", "thêm 1 nốt"),
        "có / thấy nhân" after a nodule that was already named, and a second size for a
        nodule that has one ("nốt kích thước ..."). No when the word names a nodule opened by
        features alone ("thùy phải 1/3 giữa giảm âm, nốt kích thước ..."), or adds to it.
        """
        said = ev.match.group(0)
        # the rest of the phrase: up to the next nodule word or the end of the utterance
        after = re.split(r"\||\b(?:nhân|nốt|khối)\b", self.s.text[ev.end : ev.end + 60])[0]
        if self._names_first(ev) and current.counted and set(current.values) <= _LOCATION_KEYS:
            # "có hai nhân, nhân số 1 ...": the count opened the first nodule. Only that one:
            # "nhân số 1" said again later is not the nodule being described.
            return False
        if self._says_another(ev):
            return True
        if not current.named:
            return False
        if re.match(r"(?:có|thấy|xuất hiện)\b", said):
            return True
        return (
            "size" in current.values
            and re.search(r"\b(?:kích thước|đường kính)\b", after) is not None
        )

    def target(self, ev: _Event) -> _Nodule | None:
        """Nodule a feature belongs to.

        After a new location ("thùy trái 1/3 giữa ...") a feature without "có nhân" starts a
        nodule (ASR often drops those words); otherwise it adds to the last nodule, e.g. a line
        dictated after the conclusion.
        """
        if self.mode == "lymph" or (self.cur is None and self.after_lymph):
            # "... tưới máu rốn hạch bình thường, không thấy vi vôi hóa": still the lymph nodes
            return None
        if self.cur is None:
            if self.nodules and not self.fresh_location:
                self.cur = self.nodules.pop()
            else:
                self.new_nodule(ev)
        return self.cur

    def set_feature(self, ev: _Event, key: str, value: str) -> None:
        nodule = self.target(ev)
        if nodule is not None:
            nodule.values[key] = self.suggest(ev, value, _option_label(f"nodule.{key}", value))

    def on_composition(self, ev: _Event) -> None:
        value = ev.rule.value or ""
        nodule = self.target(ev)
        if nodule is None:
            return
        current = nodule.values.get("composition")
        if current is not None and current.value == "mixed_cystic_solid" and value != current.value:
            # "nhân hỗn hợp ... tổ chức đặc" describes the solid part of a mixed nodule
            if value in ("solid", "cystic") and "predominant" not in nodule.values:
                nodule.values["predominant"] = self.suggest(
                    ev, value, _option_label("nodule.predominant", value)
                )
            return
        nodule.values["composition"] = self.suggest(
            ev, value, _option_label("nodule.composition", value)
        )

    def on_predominant(self, ev: _Event) -> None:
        self.set_feature(ev, "predominant", ev.rule.value or "")

    def on_echogenicity(self, ev: _Event) -> None:
        self.set_feature(ev, "echogenicity", ev.rule.value or "")

    def on_shape(self, ev: _Event) -> None:
        self.set_feature(ev, "shape", ev.rule.value or "")

    def on_margin(self, ev: _Event) -> None:
        self.set_feature(ev, "margin", ev.rule.value or "")

    def on_boundary(self, ev: _Event) -> None:
        self.set_feature(ev, "definition", ev.rule.value or "")

    def on_foci(self, ev: _Event) -> None:
        value = ev.rule.value or ""
        nodule = self.target(ev)
        if nodule is None:
            return
        previous = nodule.values.get("echogenic_foci")
        items = (
            list(previous.value)
            if previous is not None and isinstance(previous.value, list)
            else []
        )
        # "không có vi vôi hóa. Có một nốt vôi hóa thô": "no micro-calcification" only rules out
        # punctate foci, so another focus named with it is kept and the "none" is dropped. A
        # plain "không vôi hóa" with a calcification is a real contradiction, left for the checks.
        if value == "none" and _NO_MICRO.search(ev.match.group(0)) and set(items) - {"none"}:
            return
        if (
            value not in ("none", "punctate_echogenic_foci")
            and previous is not None
            and "none" in items
            and _NO_MICRO.search(previous.evidence.phrase)
        ):
            items = [v for v in items if v != "none"]
        if value not in items:
            items.append(value)
        label = ", ".join(_option_label("nodule.echogenic_foci", v) for v in items)
        nodule.values["echogenic_foci"] = self.suggest(ev, items, label)

    def on_foci_unspecified(self, ev: _Event) -> None:
        nodule = self.target(ev)
        if nodule is not None and "echogenic_foci" not in nodule.values:
            nodule.values["foci_unspecified"] = self.suggest(ev, True, EVIDENCE["foci_unspecified"])

    def on_tirads(self, ev: _Event) -> None:
        refs = [g for g in ev.match.groups() if g]
        level = int(self.s.number(refs[-1])) if refs else 0
        if not 1 <= level <= 5:
            return
        nodule = self.cur or (self.nodules[-1] if self.nodules else None)
        if nodule is None or self.mode == "lymph":
            return
        value = f"TR{level}"
        nodule.values["physician_tirads"] = self.suggest(ev, value, value)

    def on_numbers(self, ev: _Event) -> None:
        if self.mode != "body":
            return
        keyword = ev.match.group(1)
        span = (ev.match.group(2) or "").split()
        if keyword is None and len(span) == 1 and self.s.number(span[0]) == 1:
            return  # "một" alone is the article ("một số vùng", "một hạch"), not a 1 mm size
        values: list[float] = []
        is_cm = False
        approx = False  # a dimension read through a guess: the size is shown as approximate
        for tok in (ev.match.group(2) or "").split():
            if tok.startswith("#"):
                values.append(self.s.number(tok))
                approx = approx or int(tok[1:]) in self.s.approx
            elif tok in _UNIT_CM:
                is_cm = True
        if is_cm:
            values = [v * 10 for v in values]
        values = _drop_misheard_times(values, ev.match.group(2) or "")
        # a fourth number read right after three sizes is the volume from the machine
        # ("21 nhân 10 nhân 43 4.7"), when it is a decimal or said in ml
        heard_ml = "ml" in (ev.match.group(2) or "").split()
        fourth = len(values) == 4 and (heard_ml or not values[3].is_integer())
        if keyword != "đường kính" and fourth:
            self.put_volume(ev, values[3], approx)
            values = values[:3]
        if self.cur is not None:
            dims = values[:1] if keyword == "đường kính" else values[:3]
            if "size" in self.cur.values and keyword is None and not self.corrects_size(ev, dims):
                return
            size = _dims(dims)
            label = " x ".join(format_number(v) for v in dims) + " mm"
            self.cur.values["size"] = self.suggest(ev, size, label, approx)
            self.size_event = ev
        elif self.lobe in ("right", "left") and len(values) >= 2:
            # a lobe is always given in two or three dimensions; a lone number after "thùy
            # trái" is something else ("thùy trái 1 phần 3", a misheard segment)
            path = f"gland.{self.lobe}_lobe"
            if path in self.out and keyword is None:
                return
            label = " x ".join(format_number(v) for v in values[:3]) + " mm"
            self.out[path] = self.suggest(ev, _dims(values[:3]), label, approx)
        elif self.lobe == "isthmus" and values:
            self.out["gland.isthmus_thickness_mm"] = self.suggest(
                ev, values[0], f"{format_number(values[0])} mm", approx
            )

    def corrects_size(self, ev: _Event, dims: list[float]) -> bool:
        """Whether a size restates the one just said after a self-correction word.

        "kích thước 12.4 à không 14.2 nhân 11.6 nhân 12.8": the second size replaces the first.
        Only when nothing else was matched between the two, and never with fewer dimensions than
        the size it replaces ("12 x 9 x 8 à không 7" keeps 12 x 9 x 8 for the physician to fix).
        """
        last = self.size_event
        if last is None or self.cur is None:
            return False
        before = self.cur.values["size"].value
        said = sum(v is not None for v in before.values()) if isinstance(before, dict) else 0
        return len(dims) >= said and bool(_SIZE_FIX.search(self.s.text[last.end : ev.start]))

    def on_volume(self, ev: _Event) -> None:
        if self.mode == "body":
            self.put_volume(ev, self.s.number(ev.match.group(1)), False)

    def put_volume(self, ev: _Event, ml: float, approx: bool) -> None:
        """The dictated volume of the current nodule, else of the current lobe."""
        if not 0 < ml < 1000:
            return
        label = f"{format_number(ml)} ml"
        if self.cur is not None:
            self.cur.values["volume"] = self.suggest(ev, ml, label, approx)
        elif self.lobe in ("right", "left"):
            self.out[f"gland.{self.lobe}_lobe_volume"] = self.suggest(ev, ml, label, approx)

    def on_gland_texture(self, ev: _Event) -> None:
        self.close_nodule()
        groups = {g for g in ev.match.groups() if g}
        if "đồng nhất" in groups:
            value = "homogeneous"
        elif groups & _HYPO_WORDS:
            value = "hypo_heterogeneous"  # "nhu mô giảm âm (không đồng nhất)"
        elif "không đồng nhất" in groups:
            value = "heterogeneous"
        else:
            return
        self.out["gland.echotexture"] = self.suggest(
            ev, value, _option_label("gland.echotexture", value)
        )

    def on_vascularity(self, ev: _Event) -> None:
        value = ev.rule.value or _VASCULARITY.get(ev.match.group(1) or "", "")
        if not value:
            return
        if self.cur is not None and self.mode == "body":
            self.cur.values["other_description"] = self.suggest(
                ev, self.s.render(ev.start, ev.end), EVIDENCE["other_description"]
            )
            return
        self.out["gland.vascularity"] = self.suggest(
            ev, value, _option_label("gland.vascularity", value)
        )

    def on_mobility(self, ev: _Event) -> None:
        self.out["gland.mobility"] = self.suggest(ev, "normal", "di động theo nhịp nuốt")

    def on_lymph(self, ev: _Event) -> None:
        side = _SIDES.get(ev.match.group(1) or "")
        if self.mode == "lymph" and side is None:
            return  # "có một hạch", "rốn hạch" continue the current description
        self.start_mode("lymph", ev, ev.start)
        self.lymph_side = side
        self.after_lymph = True

    def on_lymph_normal(self, ev: _Event) -> None:
        # "hạch cổ trái không thấy hạch bệnh lý": the side was named just before
        current = self.lymph_side if self.mode == "lymph" else None
        self.end_mode(ev.start)
        self.close_nodule()
        self.after_lymph = True
        self.set_lymph_normal(ev, current)

    def set_lymph_normal(self, ev: _Event, current_side: str | None = None) -> None:
        side = ev.match.group(1)
        sides = [current_side] if current_side and side is None else ["right", "left"]
        if side in ("phải", "bên phải"):
            sides = ["right"]
        elif side in ("trái", "bên trái"):
            sides = ["left"]
        for s in sides:
            self.out[f"lymph.{s}.status"] = self.suggest(
                ev, "normal", _option_label("lymph.status", "normal")
            )

    def on_conclusion(self, ev: _Event) -> None:
        self.start_mode("conclusion", ev, ev.end)
        self.conclusion_segment = self.s.segment_index(ev.start)

    def on_comparison(self, ev: _Event) -> None:
        if self.mode == "conclusion":
            return
        # a comparison remark refers to the nodule just described, so it stays open
        self.start_mode("comparison", ev, ev.end, close=False)

    def on_postop(self, ev: _Event) -> None:
        side = ev.match.group(1) if ev.match.lastindex else None
        value = ev.rule.value or ("right_lobectomy" if side == "phải" else "left_lobectomy")
        self.out["postop.procedure"] = self.suggest(
            ev, value, _option_label("postop.procedure", value)
        )

    def on_postop_remnant(self, ev: _Event) -> None:
        value = ev.rule.value or ""
        self.out["postop.remnant"] = self.suggest(ev, value, _option_label("postop.remnant", value))

    def on_postop_bed(self, ev: _Event) -> None:
        self.start_mode("postop_bed", ev, ev.end)

    def finish(self) -> ExtractionResult:
        self.end_mode(len(self.s.text))
        self.close_nodule()
        if self.impression:
            ev_seg = self.s.segments[-1]
            text = "; ".join(self.impression)
            self.out["impression"] = Suggestion(
                value=text,
                evidence=Evidence(
                    segment_id=ev_seg.id,
                    quote=ev_seg.text,
                    phrase=text,
                    rule="conclusion",
                    rule_label=EVIDENCE["conclusion"],
                    at=ev_seg.at,
                ),
            )
        self.nodules = _merge_repeats(
            self.nodules, {seg.id: i for i, seg in enumerate(self.s.segments)}
        )
        for nodule in self.nodules:
            _apply_inferences(nodule)
            for key, sug in nodule.values.items():
                self.out[f"nodules.{nodule.id}.{key}"] = sug
        return ExtractionResult(
            suggestions=self.out,
            nodule_ids=[n.id for n in self.nodules],
            nodule_evidence={n.id: n.evidence for n in self.nodules},
            nodule_anchors=nodule_anchors(
                [(n.id, n.evidence.segment_id) for n in self.nodules],
                {seg.id: seg.text for seg in self.s.segments},
            ),
        )


def _segments_of(nodule: _Nodule, index: dict[str, int]) -> list[int]:
    return [index[nodule.evidence.segment_id]] + [
        index[s.evidence.segment_id] for s in nodule.values.values()
    ]


def _repeats(prev: _Nodule, nxt: _Nodule, index: dict[str, int]) -> bool:
    """Whether ``nxt`` is the physician saying ``prev`` again after the ASR misheard a word.

    The repeat comes right after the sentences that described ``prev``, is not announced as
    another nodule, comes before ``prev`` has a size and contradicts none of its values: it
    only repeats or completes what was heard. A whole sentence said again is one utterance
    and shares at least two values with ``prev``. A part of it re-read without a location of
    its own (its lobe is the one carried over from ``prev``'s sentence) shares at least one;
    it may take a few consecutive attempts ("có nhân đặc giảm âm", "nhân đặc khảm âm").
    """
    if nxt.said_another or "size" in prev.values:
        return False
    # values carried over from the location said for prev were not said again
    own = {k: v for k, v in nxt.values.items() if prev.values.get(k) != v}
    if not own:
        return False
    prev_segs = _segments_of(prev, index)
    next_segs = [index[nxt.evidence.segment_id]] + [
        index[v.evidence.segment_id] for v in own.values()
    ]
    partial = not own.keys() & {"lobe", "segment"}
    said = sorted(set(next_segs))
    consecutive = said == list(range(said[0], said[-1] + 1))
    if not (consecutive if partial else len(said) == 1) or said[0] <= prev_segs[0]:
        return False
    if said[0] > max(prev_segs) + 1:
        return False
    shared = prev.values.keys() & own.keys()
    if any(prev.values[k].value != own[k].value for k in shared):
        return False
    return len(shared) >= (1 if partial else 2)


def _merge_repeats(nodules: list[_Nodule], index: dict[str, int]) -> list[_Nodule]:
    """Fold repeated sentences into the nodule they repeat, then number nodules again."""
    out: list[_Nodule] = []
    for nodule in nodules:
        if out and _repeats(out[-1], nodule, index):
            for key, sug in nodule.values.items():
                out[-1].values.setdefault(key, sug)  # the repeat completes, never overwrites
            continue
        out.append(nodule)
    for nid, nodule in enumerate(out, start=1):
        if nodule.id != nid:
            label = NODULE_LABEL.format(index=nodule.id)
            nodule.evidence = nodule.evidence.model_copy(
                update={
                    "rule_label": nodule.evidence.rule_label.replace(
                        label, NODULE_LABEL.format(index=nid)
                    )
                }
            )
            nodule.id = nid
    return out


def nodule_anchors(
    nodules: Sequence[tuple[int, str]], segment_texts: dict[str, str]
) -> dict[int, str]:
    """Identity of each nodule, tied to the transcript segment that introduced it.

    Segment ids are stable across edits, so a nodule that is the only one introduced in its
    segment keeps its identity when the segment is reworded, other segments change, or nodules
    before it disappear. When a segment introduces several nodules, their order within it is
    only trusted for that exact text: editing such a segment gives them new identities, so a
    physician edit is never carried over to a neighbour by position.

    Args:
        nodules: (nodule id, id of the segment that introduced it), in dictation order.
        segment_texts: Current text of each segment.

    Returns:
        Nodule id -> anchor string.
    """
    per_segment: dict[str, list[int]] = {}
    for nid, segment_id in nodules:
        per_segment.setdefault(segment_id, []).append(nid)
    out: dict[int, str] = {}
    for segment_id, ids in per_segment.items():
        if len(ids) == 1:
            out[ids[0]] = f"seg:{segment_id}"
            continue
        text = segment_texts.get(segment_id, "")
        digest = hashlib.sha1(text.encode("utf-8")).hexdigest()[:10]
        for ordinal, nid in enumerate(ids, start=1):
            out[nid] = f"seg:{segment_id}:{ordinal}:{digest}"
    return out


def _lymph_impression(text: str) -> str | None:
    """Impression of a described lymph node; None leaves the choice to the physician."""
    for value, cue in _NODE_CUES:
        if cue.search(text):
            return value
    return None


def _apply_inferences(nodule: _Nodule) -> None:
    """Ontology inference rules (e.g. N01: an echogenicity without a composition is solid).

    The inferred value keeps the evidence of the phrase it was read from and the rule id, so
    the physician sees it as inferred.
    """
    values = nodule.values
    for rule in get_ontology().inferences:
        if any(f not in values for f in rule.when_present) or any(
            f in values for f in rule.when_missing
        ):
            continue
        source = values[rule.when_present[0]]
        for key, value in rule.set.items():
            label = _option_label(f"nodule.{key}", value)
            feature = FIELD_LABELS[f"nodule.{key}"]
            values[key] = Suggestion(
                value=value,
                evidence=source.evidence.model_copy(
                    update={
                        "rule": rule.id,
                        "rule_label": (
                            EVIDENCE["inferred"].format(
                                feature=feature, phrase=source.evidence.phrase, value=label
                            )
                        ),
                    }
                ),
            )


def _drop_misheard_times(values: list[float], span: str) -> list[float]:
    """Remove a 5 that stands for "nhân" in a size read without separators.

    ASR often hears "nhân" as "năm" (5): "mười lăm năm mười hai năm bốn mươi lăm" is
    15 x 12 x 45, not 15, 5, 12, 5, 45. Only when no separator was heard at all and there are
    more numbers than three dimensions (a trailing decimal is the volume and is kept).
    """
    words = span.split()
    if "nhân" in words or "x" in words:
        return values
    volume = values[-1:] if values and not values[-1].is_integer() else []
    dims = values[: len(values) - len(volume)]
    i = 1
    while len(dims) > 3 and i < len(dims) - 1:
        if dims[i] == 5:
            del dims[i]
        else:
            i += 1
    return dims + volume if len(dims) <= 3 else values


def _dims(values: list[float]) -> dict[str, float | None]:
    padded: list[float | None] = [*values[:3], None, None, None]
    return {"length_mm": padded[0], "width_mm": padded[1], "ap_mm": padded[2]}


def extract(
    segments: Sequence[SegmentInput], extra_rules: Sequence[CompiledRule] = ()
) -> ExtractionResult:
    """Extract suggestions from the final transcript segments, in dictation order.

    Args:
        segments: Final transcript segments in dictation order.
        extra_rules: Rules of one physician's voice profile (see ``voice.compile_variants``),
            tried after the standard lexicon.
    """
    stream = _Stream(segments)
    events = _match_events(stream, extra_rules)
    body = {stream.segment_index(ev.start) for ev in events if ev.rule.kind in _BODY_KINDS}
    machine = _Machine(stream, body)
    for ev in events:
        machine.handle(ev)
    return machine.finish()
