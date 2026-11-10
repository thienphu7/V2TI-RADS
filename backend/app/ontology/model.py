"""Typed model of the TI-RADS ontology (data/ontology/tirads.yaml).

The model validates the knowledge itself when it is loaded: every value a constraint, an
inference or a scoring default names must exist, every scored ACR value has points, and the
scored categories match the fields marked as ACR categories. A broken ontology fails at start-up
and in CI rather than as a wrong report.
"""

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

NODULE_PREFIX = "nodule."


class FieldKind(StrEnum):
    """How a field is edited in the findings panel."""

    CHOICE = "choice"
    MULTI = "multi"
    DIMS = "dims"
    NUMBER = "number"
    TEXT = "text"
    FLAG = "flag"


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Value(_Frozen):
    """One allowed value of a field, with everything known about it."""

    label: str
    acr: str | None = None
    points: int | None = None
    gloss: str | None = None
    report: str | None = None
    say: tuple[str, ...] = ()
    patterns: tuple[str, ...] = ()
    asr: tuple[str, ...] = ()
    exclusive: bool = False
    fna: bool = False
    cues: tuple[str, ...] = ()
    cue_priority: int | None = None
    nodule_only: bool = False


class PromptSpec(_Frozen):
    """How a field is explained to the SLM."""

    title: str
    target: str
    notes: tuple[str, ...] = ()


class OntologyField(_Frozen):
    """A report field: its kind, labels, values and roles."""

    label: str
    kind: FieldKind
    acr_category: str | None = None
    description: str | None = None
    eval: Literal["field", "critical"] | None = None
    prompt: PromptSpec | None = None
    values: dict[str, Value] = Field(default_factory=dict)
    values_from: Literal["tr_levels"] | None = None
    note: str | None = None


class Standard(_Frozen):
    """The guideline the ontology encodes."""

    rules_version: str
    source: str
    reference: str


class Note(_Frozen):
    """A list of values with the reason it exists."""

    note: str = ""
    values: tuple[str, ...]


class UndescribedDefaultsSpec(_Frozen):
    """Values for categories the physician does not describe on some nodule types."""

    note: str = ""
    applies_to: tuple[dict[str, str], ...] = ()
    values: dict[str, str | tuple[str, ...]] = Field(default_factory=dict)


class TrLevelSpec(_Frozen):
    """Points range and ACR name of one TR level."""

    level: str
    min_points: int
    max_points: int | None
    name: str


class Thresholds(_Frozen):
    """Largest-dimension thresholds (mm) for FNA and follow-up."""

    fna_min: float | None
    follow_up_min: float | None


class FnaAlwaysRule(_Frozen):
    """A TR level (optionally only at some locations) that always gets FNA, whatever the size."""

    id: str
    level: str
    locations: tuple[str, ...] = ()  # empty = any location
    reason: str


class FnaAlways(_Frozen):
    """Department rules stricter than the ACR size thresholds."""

    note: str = ""
    rules: tuple[FnaAlwaysRule, ...] = ()


class Scoring(_Frozen):
    """ACR point rules that are not properties of a single value."""

    categories: tuple[str, ...]
    echogenic_foci_additive: bool = True
    exempt_compositions: Note
    undescribed_defaults: UndescribedDefaultsSpec = UndescribedDefaultsSpec()
    tr_levels: tuple[TrLevelSpec, ...]
    tr_levels_note: str = ""
    recommendations_mm: dict[str, Thresholds]
    follow_up_schedule: dict[str, str] = Field(default_factory=dict)
    fna_always: FnaAlways = FnaAlways()


class NotIn(_Frozen):
    """Matches any value outside the list."""

    not_: tuple[str, ...] = Field(alias="not")


class Inference(_Frozen):
    """A value read from dictation that does not say it outright (flagged to the physician)."""

    id: str
    issue: str
    source: str
    when_present: tuple[str, ...]
    when_missing: tuple[str, ...] = ()
    set: dict[str, str]
    prompt: str
    message: str


class Constraint(_Frozen):
    """A combination of nodule values that contradicts ACR TI-RADS."""

    id: str
    source: str
    severity: Literal["info", "warning", "error"]
    if_: dict[str, tuple[str, ...]] = Field(alias="if")
    anchor: str | None = None  # field the issue points at; default: first at fault
    forbid: dict[str, tuple[str, ...] | NotIn]
    message: str


@dataclass(frozen=True)
class Violation:
    """A constraint broken by one nodule; ``features`` are the (field, value) pairs at fault."""

    constraint: Constraint
    features: tuple[tuple[str, str], ...]


NoduleValue = str | Sequence[str] | None


def _as_items(value: object) -> tuple[str, ...]:
    if isinstance(value, str):
        return (value,)
    if isinstance(value, list | tuple):
        return tuple(v for v in value if isinstance(v, str))
    return ()


class Ontology(_Frozen):
    """The whole ontology."""

    ontology_version: str
    extraction_schema_version: str
    standard: Standard
    fields: dict[str, OntologyField]
    scoring: Scoring
    inferences: tuple[Inference, ...] = ()
    constraints: tuple[Constraint, ...] = ()

    @model_validator(mode="after")
    def _fill_and_check(self) -> "Ontology":
        levels = {
            t.level: Value(label=t.level, acr=f"{t.level} {t.name}") for t in self.scoring.tr_levels
        }
        for key, spec in self.fields.items():
            if spec.values_from == "tr_levels":
                self.fields[key] = spec.model_copy(update={"values": levels})
        _check_scoring(self)
        _check_rules(self)
        return self

    # -- lookups -------------------------------------------------------------------------
    def field(self, key: str) -> OntologyField:
        """Field by key ("nodule.margin")."""
        return self.fields[key]

    def values(self, key: str) -> tuple[str, ...]:
        """Allowed values of a field, in order."""
        return tuple(self.fields[key].values)

    def nodule_values(self, name: str) -> tuple[str, ...]:
        """Allowed values of a nodule field by short name ("margin")."""
        return self.values(NODULE_PREFIX + name)

    def option_labels(self) -> dict[str, dict[str, str]]:
        """Field key -> value -> Vietnamese label, for every field with values."""
        return {
            key: {v: val.label for v, val in spec.values.items()}
            for key, spec in self.fields.items()
            if spec.values
        }

    def field_labels(self) -> dict[str, str]:
        """Field key -> Vietnamese label."""
        return {key: spec.label for key, spec in self.fields.items()}

    def acr_fields(self) -> dict[str, str]:
        """ACR category -> field key."""
        return {spec.acr_category: key for key, spec in self.fields.items() if spec.acr_category}

    def acr_terms(self) -> dict[str, dict[str, str]]:
        """ACR category -> value -> English ACR lexicon term."""
        return {
            cat: {v: val.acr for v, val in self.fields[key].values.items() if val.acr}
            for cat, key in self.acr_fields().items()
        }

    def points(self) -> dict[str, dict[str, int]]:
        """ACR category -> value -> points."""
        return {
            cat: {
                v: val.points
                for v, val in self.fields[key].values.items()
                if val.points is not None
            }
            for cat, key in self.acr_fields().items()
        }

    def report_phrases(self, key: str) -> dict[str, str]:
        """Value -> phrase used in the printed report."""
        return {v: val.report for v, val in self.fields[key].values.items() if val.report}

    def flagged(self, key: str, flag: Literal["fna", "exclusive"]) -> tuple[str, ...]:
        """Values of a field that carry a boolean property."""
        return tuple(v for v, val in self.fields[key].values.items() if getattr(val, flag))

    def eval_fields(self, role: Literal["field", "critical"]) -> tuple[str, ...]:
        """Field keys scored in the benchmark with this role."""
        return tuple(k for k, spec in self.fields.items() if spec.eval == role)

    def term(self, key: str, phrase: str) -> str:
        """Value a `say` phrase stands for (KeyError when the ontology does not list it)."""
        for value, val in self.fields[key].values.items():
            if phrase in val.say:
                return value
        raise KeyError(f"{key}: no value is said as {phrase!r}")

    def inference(self, rule_id: str) -> Inference:
        """Inference rule by id."""
        return next(i for i in self.inferences if i.id == rule_id)

    def content_hash(self) -> str:
        """Short hash of the knowledge, used to version prompts and benchmark runs."""
        raw = json.dumps(self.model_dump(mode="json", by_alias=True), sort_keys=True)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:8]

    # -- constraints ---------------------------------------------------------------------
    def violations(self, nodule: Mapping[str, NoduleValue]) -> list[Violation]:
        """Constraints broken by one nodule's values (keyed by short field name)."""
        out: list[Violation] = []
        for c in self.constraints:
            if not all(set(_as_items(nodule.get(f))) & set(vs) for f, vs in c.if_.items()):
                continue
            features: list[tuple[str, str]] = []
            for f, rule in c.forbid.items():
                for item in _as_items(nodule.get(f)):
                    bad = item not in rule.not_ if isinstance(rule, NotIn) else item in rule
                    if bad:
                        features.append((f, item))
            if features:
                out.append(Violation(constraint=c, features=tuple(features)))
        return out


def _check_scoring(onto: Ontology) -> None:
    acr = onto.acr_fields()
    if set(acr) != set(onto.scoring.categories):
        raise ValueError(f"scoring.categories {onto.scoring.categories} != ACR fields {set(acr)}")
    for key in acr.values():
        unscored = [v for v, val in onto.fields[key].values.items() if val.points is None]
        if unscored:
            raise ValueError(f"{key}: values without points: {unscored}")
    _require(onto, "nodule.composition", onto.scoring.exempt_compositions.values, "exempt")
    defaults = onto.scoring.undescribed_defaults
    for cat, value in defaults.values.items():
        _require(onto, NODULE_PREFIX + cat, _as_items(value), "undescribed_defaults")
    for match in defaults.applies_to:
        for f, v in match.items():
            _require(onto, NODULE_PREFIX + f, (v,), "undescribed_defaults.applies_to")
    levels = [t.level for t in onto.scoring.tr_levels]
    if sorted(onto.scoring.recommendations_mm) != sorted(levels):
        raise ValueError("recommendations_mm must list every TR level")


def _check_rules(onto: Ontology) -> None:
    for inf in onto.inferences:
        for f, v in inf.set.items():
            _require(onto, NODULE_PREFIX + f, (v,), f"inference {inf.id}")
        for f in (*inf.when_present, *inf.when_missing):
            if NODULE_PREFIX + f not in onto.fields:
                raise ValueError(f"inference {inf.id}: unknown field {f}")
    for c in onto.constraints:
        for f, vs in c.if_.items():
            _require(onto, NODULE_PREFIX + f, vs, f"constraint {c.id}")
        for f, rule in c.forbid.items():
            listed = rule.not_ if isinstance(rule, NotIn) else rule
            _require(onto, NODULE_PREFIX + f, listed, f"constraint {c.id}")


def _require(onto: Ontology, key: str, values: Sequence[str], where: str) -> None:
    if key not in onto.fields:
        raise ValueError(f"{where}: unknown field {key}")
    unknown = set(values) - set(onto.fields[key].values)
    if unknown:
        raise ValueError(f"{where}: {key} has no value(s) {sorted(unknown)}")
