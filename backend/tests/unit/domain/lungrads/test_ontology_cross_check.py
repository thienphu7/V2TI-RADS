"""Every row of a pack's `assessment` block against the engine (ADR 0012 §3), for each version.

For each exam rule, lesion rule and upgrade of the two Lung-RADS ontologies, inputs are built from
the row's `when` values (every combination) and on both sides of each size boundary (mean diameter,
and volume where the version has one); inside, the engine must give the row's category and fire
its id; outside, it must not fire it. A sweep over many lesions shows that the engine fires no rule
the pack does not name. Synthetic inputs only.
"""

import itertools
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

import pytest

from app.domain.lungrads.assess import assess_exam
from app.domain.lungrads.models import Category, ExamInput, Lesion, NoduleInput, RuleId
from app.domain.lungrads.rules import LUNGRADS_2022, LUNGRADS_2026, LungRadsRules
from tests.unit.domain.lungrads.ontology_data import V2022, V2026, load_ontology

# ontology inferences the engine applies itself
ENGINE_INFERENCES = {RuleId.I02}
# a solid baseline nodule of each category, for exam rules and the 4X upgrade
SOLID_MM = {"2": 5.0, "3": 7.0, "4A": 10.0, "4B": 16.0}
SIZE_FIELDS = {
    "nodule.mean_diameter_mm": {"mm": "mean_diameter_mm", "mm3": "volume_mm3"},
    "nodule.solid_component_mm": {
        "mm": "solid_component_mm",
        "mm3": "solid_component_volume_mm3",
    },
}
PART_SOLID_TOTAL = {"mm": 10.0, "mm3": 524.0}  # when a row bounds the solid component only


@dataclass(frozen=True)
class Pack:
    """One version: its ontology, the engine's rules for it, and how fine a size is read."""

    form_id: str
    rules: LungRadsRules
    step: dict[str, float]  # by unit: the distance between two readings
    # row values the engine scores under an awaiting-review rule instead of the row
    overridden: dict[tuple[str, str, Any], tuple[RuleId, Category]] = field(default_factory=dict)

    @property
    def fields(self) -> dict[str, Any]:
        return load_ontology(self.form_id)["fields"]

    @property
    def thresholds(self) -> dict[str, Any]:
        return load_ontology(self.form_id)["thresholds"]

    def rows(self, group: str) -> list[dict[str, Any]]:
        return load_ontology(self.form_id)["assessment"].get(group, [])

    @property
    def row_ids(self) -> set[str]:
        groups = ("exam_rules", "rules", "upgrades", "unclassified")
        return {row["id"] for group in groups for row in self.rows(group)}

    @property
    def awaiting_review(self) -> set[RuleId]:
        """Engine rules with no row in the ACR table, listed until a physician decides."""
        return {RuleId(row["id"]) for row in self.rows("awaiting_review")}


PACKS = [
    Pack(
        V2022,
        LUNGRADS_2022,
        {"mm": 0.1, "mm3": 1.0},
        {("C4A-THICK-WALLED", "cyst.change", "stable"): (RuleId.P4, Category.C3)},
    ),
    Pack(V2026, LUNGRADS_2026, {"mm": 1.0}),
]
EACH_PACK = pytest.mark.parametrize("pack", PACKS, ids=lambda p: p.form_id)


@EACH_PACK
def test_every_ontology_row_is_an_engine_rule(pack: Pack) -> None:
    assert pack.row_ids - {r.value for r in RuleId} == set()


def test_every_engine_rule_has_an_ontology_row_or_awaits_review() -> None:
    known = set().union(*({RuleId(i) for i in p.row_ids} | p.awaiting_review for p in PACKS))
    assert set(RuleId) == known | ENGINE_INFERENCES


@EACH_PACK
def test_engine_inferences_are_ontology_inferences(pack: Pack) -> None:
    inferences = {row["id"] for row in load_ontology(pack.form_id)["inferences"]}
    assert {r.value for r in ENGINE_INFERENCES} <= inferences


@EACH_PACK
def test_every_lesion_kind_of_the_ontology_is_an_engine_lesion(pack: Pack) -> None:
    assert {row["lesion"] for row in pack.rows("rules")} <= {k.value for k in Lesion}


# --- building inputs from ontology field keys -------------------------------------------------


def engine_field(key: str) -> tuple[str, str]:
    """Model ("nodule" or "exam") and attribute of an ontology field key.

    The engine keeps the field name on its own model and the group as a prefix otherwise.
    """
    group, name = key.split(".", 1)
    if group == "nodule":
        return "nodule", name
    if group in ("airway", "cyst"):
        return "nodule", f"{group}_{name}"
    if group == "exam":
        return "exam", name
    return "exam", f"{group}_{name}"


def split(pack: Pack, values: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Ontology field values -> (NoduleInput kwargs, ExamInput kwargs)."""
    nodule: dict[str, Any] = {}
    exam: dict[str, Any] = {}
    for key, value in values.items():
        model, name = engine_field(key)
        given = (value,) if pack.fields[key]["kind"] == "multi" else value
        (nodule if model == "nodule" else exam)[name] = given
    return nodule, exam


def lesion(kind: str, **values: Any) -> NoduleInput:
    """A lesion from plain ontology values (strings, as the YAML holds them)."""
    return NoduleInput.model_validate({"lesion": kind, **values})


def combinations(when: dict[str, list[Any]]) -> Iterator[dict[str, Any]]:
    keys = list(when)
    for values in itertools.product(*(when[k] for k in keys)):
        yield dict(zip(keys, values, strict=True))


def lesion_defaults(row: dict[str, Any]) -> dict[str, Any]:
    """Ontology values a row leaves open, filled so the engine can score the lesion."""
    lesion = row["lesion"]
    if lesion == "airway":
        return {"airway.evolution": "baseline"}
    if lesion == "cyst":
        return {"cyst.type": "thick_walled", "cyst.change": "baseline"}
    # stepped rows (prior category) are about stable or smaller lesions
    evolution = "stable" if "nodule.prior_category" in row["when"] else "baseline"
    return {"nodule.attenuation": "solid", "nodule.evolution": evolution}


# --- boundaries -------------------------------------------------------------------------------


def bounds(pack: Pack, spec: dict[str, str], unit: str) -> tuple[float | None, float | None]:
    low = pack.thresholds[spec["min"]][unit] if "min" in spec else None
    high = pack.thresholds[spec["lt"]][unit] if "lt" in spec else None
    return low, high


def boundary_points(pack: Pack, spec: dict[str, str], unit: str) -> list[tuple[float, bool]]:
    """(value, inside the range) on both sides of each bound of a half-open range."""
    low, high = bounds(pack, spec, unit)
    step = pack.step[unit]
    points: list[tuple[float, bool]] = []
    if low is not None:
        points += [(low, True), (round(low - step, 1), False)]
    if high is not None:
        points += [(round(high - step, 1), True), (high, False)]
    return points


def typical(pack: Pack, spec: dict[str, str], unit: str) -> float:
    """A value inside the range."""
    low, high = bounds(pack, spec, unit)
    if low is not None:
        return low
    assert high is not None
    return round(high - pack.step[unit], 1)


def sizes(
    pack: Pack, row: dict[str, Any], attenuation: str | None
) -> Iterator[tuple[str, dict[str, float], bool]]:
    """(label, size kwargs, inside) around every bound of the row's size ranges."""
    ranges = {k: row[k] for k in ("size", "solid_component") if k in row}
    if not ranges:
        if row["lesion"] == "nodule":
            total = PART_SOLID_TOTAL["mm"] if attenuation == "part_solid" else SOLID_MM["3"]
            yield "", {"mean_diameter_mm": total}, True
        else:
            yield "", {}, True
        return
    for unit in pack.step:
        for tested, spec in ranges.items():
            for value, inside in boundary_points(pack, spec, unit):
                kw = {SIZE_FIELDS[spec["field"]][unit]: value}
                other = next((s for k, s in ranges.items() if k != tested), None)
                total_name = SIZE_FIELDS["nodule.mean_diameter_mm"][unit]
                solid_name = SIZE_FIELDS["nodule.solid_component_mm"][unit]
                if tested == "size" and other is not None:
                    # a part within the whole
                    kw[solid_name] = min(typical(pack, other, unit), value)
                elif tested == "solid_component":
                    whole = typical(pack, other, unit) if other else PART_SOLID_TOTAL[unit]
                    kw[total_name] = max(whole, value)
                side = "in" if inside else "out"
                yield f"{tested}={value:g}{unit}-{side}", kw, inside


# --- cases ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Case:
    """An input built from a row: the expected category and rule, or a rule that must not fire."""

    pack: Pack
    exam: ExamInput
    rule: RuleId
    category: Category | None  # None: the rule must not fire
    suggest_only: bool = False

    def assess(self) -> Any:
        return assess_exam(self.exam, self.pack.rules)


def param(case: Case, label: str) -> Any:
    return pytest.param(case, id=f"{case.pack.form_id}-{label}")


def label(values: dict[str, Any]) -> str:
    return ",".join(f"{k.split('.', 1)[1]}={v}" for k, v in values.items())


def lesion_cases() -> Iterator[Any]:
    for pack, row in ((p, r) for p in PACKS for r in p.rows("rules")):
        for values in combinations(row["when"]):
            filled = {**lesion_defaults(row), **values}
            override = next(
                (
                    hit
                    for (row_id, key, value), hit in pack.overridden.items()
                    if row_id == row["id"] and filled.get(key) == value
                ),
                None,
            )
            for size_label, size_kw, inside in sizes(pack, row, filled.get("nodule.attenuation")):
                nodule_kw, exam_kw = split(pack, filled)
                nodule = lesion(row["lesion"], **nodule_kw, **size_kw)
                exam = ExamInput.model_validate({"nodules": (nodule,), **exam_kw})
                if not inside:
                    case = Case(pack, exam, RuleId(row["id"]), None)
                elif override is not None:
                    case = Case(pack, exam, override[0], override[1])
                else:
                    case = Case(pack, exam, RuleId(row["id"]), Category(row["category"]))
                yield param(case, f"{row['id']}[{label(values)}]{size_label}")
            for key, values_unless in row.get("unless", {}).items():
                for value in values_unless:
                    nodule_kw, exam_kw = split(pack, {**filled, key: value})
                    nodule = lesion(row["lesion"], **nodule_kw)
                    exam = ExamInput.model_validate({"nodules": (nodule,), **exam_kw})
                    case = Case(pack, exam, RuleId(row["id"]), None)
                    yield param(case, f"{row['id']}[{label(values)}]unless-{key}={value}")


def exam_cases() -> Iterator[Any]:
    for pack, row in ((p, r) for p in PACKS for r in p.rows("exam_rules")):
        for values in combinations(row["when"]):
            _, exam_kw = split(pack, values)
            # (label, size of the solid nodule, whether the rule applies)
            sized = [("", 7.0, True)]
            if "solid_nodule" in row:
                points = boundary_points(pack, row["solid_nodule"], "mm")
                sized = [(f"solid={mm:g}", mm, inside) for mm, inside in points]
            for size_label, mm, inside in sized:
                counted = "lungs.nodule_count" in row["when"]
                solid = lesion("nodule", attenuation="solid", mean_diameter_mm=mm)
                nodules = () if counted else (solid,)
                exam = ExamInput.model_validate({"nodules": nodules, **exam_kw})
                suggest_only = bool(row.get("suggest_only"))
                category = Category(row["category"])
                if suggest_only:
                    alone = assess_exam(ExamInput(nodules=nodules), pack.rules)
                    category = alone.category or category
                rule = RuleId(row["id"])
                case = Case(pack, exam, rule, category if inside else None, suggest_only)
                yield param(case, f"{row['id']}[{label(values)}]{size_label}")
                for key, excluded in row.get("unless", {}).items():
                    _, more = split(pack, {key: excluded[0]})
                    exam = ExamInput.model_validate({"nodules": nodules, **exam_kw, **more})
                    yield param(
                        Case(pack, exam, rule, None), f"{row['id']}{size_label}unless-{key}"
                    )


def upgrade_cases() -> Iterator[Any]:
    for pack, row in ((p, r) for p in PACKS for r in p.rows("upgrades")):
        below = [c for c in SOLID_MM if c not in row["from"]]
        for key, values in row["when_any"].items():
            for value in values:
                nodule_kw, exam_kw = split(pack, {key: value})
                for code in [*row["from"], *below]:
                    nodule = lesion(
                        "nodule",
                        attenuation="solid",
                        evolution="baseline",
                        mean_diameter_mm=SOLID_MM[code],
                        **nodule_kw,
                    )
                    inside = code in row["from"]
                    case = Case(
                        pack,
                        ExamInput.model_validate({"nodules": (nodule,), **exam_kw}),
                        RuleId(row["id"]),
                        Category(code) if inside else None,
                        suggest_only=bool(row.get("confirm")),
                    )
                    side = "from" if inside else "below"
                    yield param(case, f"{row['id']}[{key}={value}]{side}-{code}")


def unclassified_cases() -> Iterator[Any]:
    for pack, row in ((p, r) for p in PACKS for r in p.rows("unclassified")):
        for values in combinations(row["when"]):
            nodule_kw, _ = split(pack, {**lesion_defaults(row), **values})
            exam = ExamInput(nodules=(lesion(row["lesion"], **nodule_kw),))
            yield param(Case(pack, exam, RuleId(row["id"]), None), f"{row['id']}[{label(values)}]")


@pytest.mark.parametrize("case", list(lesion_cases()))
def test_lesion_row(case: Case) -> None:
    a = case.assess().nodules[0]
    if case.category is None:
        assert case.rule not in a.rules
    else:
        assert case.rule in a.rules
        assert a.category == case.category


@pytest.mark.parametrize("case", list(exam_cases()))
def test_exam_row(case: Case) -> None:
    result = case.assess()
    if case.category is None:
        assert case.rule not in result.rules and not result.suggest_0
        return
    assert case.rule in result.rules
    assert result.category == case.category
    if case.suggest_only:
        assert result.suggest_0


@pytest.mark.parametrize("case", list(upgrade_cases()))
def test_upgrade_row(case: Case) -> None:
    # 4X is suggested (`confirm: true`): the lesion keeps its category
    a = case.assess().nodules[0]
    if case.category is None:
        assert case.rule not in a.rules
        assert not a.suggest_4x
    else:
        assert case.rule in a.rules
        assert a.category == case.category
        assert a.suggest_4x is case.suggest_only


@pytest.mark.parametrize("case", list(unclassified_cases()))
def test_unclassified_row(case: Case) -> None:
    result = case.assess()
    (a,) = result.nodules
    assert a.category is None and a.status == "not_categorized"
    assert a.rules == [case.rule]
    assert result.category == Category.C1 and result.complete


@EACH_PACK
def test_the_cross_check_reaches_every_ontology_row(pack: Pack) -> None:
    reached = {
        p.values[0].rule
        for p in [*lesion_cases(), *exam_cases(), *upgrade_cases()]
        if p.values[0].pack is pack and p.values[0].category is not None
    }
    reached |= {p.values[0].rule for p in unclassified_cases() if p.values[0].pack is pack}
    assert {r.value for r in reached} >= pack.row_ids


def _sweep(pack: Pack) -> Iterator[ExamInput]:
    """Lesions of every kind, evolution and size step, with the prior categories that matter."""

    def values(key: str) -> list[str | None]:
        spec = pack.fields.get(key)
        if spec is None:
            return [None]
        source = pack.fields[spec["values_from"]] if "values_from" in spec else spec
        return [None, *source["values"]]

    evolutions = values("nodule.evolution")
    for attenuation, evolution, mean, solid, prior, benign in itertools.product(
        values("nodule.attenuation"), evolutions, (3, 5, 5.5, 7, 9, 16, 31), (None, 3, 5, 7, 9),
        (None, "0", "2", "3", "4A", "4B", "4X"), (False, True),
    ):  # fmt: skip
        juxtapleural = {
            "juxtapleural": "perifissural", "pleural_contact": True, "pleural_tenting": False,
            "margin": "smooth", "shape_2d": "oval",
        }  # fmt: skip
        yield ExamInput(
            nodules=(
                lesion(
                    "nodule",
                    attenuation=attenuation,
                    evolution=evolution,
                    mean_diameter_mm=mean,
                    solid_component_mm=solid,
                    prior_category=prior,
                    **(juxtapleural if benign else {}),
                ),
            )
        )
    for level, evolution, air in itertools.product(
        values("airway.nodule"), evolutions, (False, True)
    ):
        yield ExamInput(
            nodules=(
                lesion(
                    "airway",
                    airway_nodule=level,
                    airway_evolution=evolution,
                    airway_contains_air=air,
                    mean_diameter_mm=7,
                ),
            )
        )
    for kind, change, part, part_change in itertools.product(
        values("cyst.type"),
        values("cyst.change"),
        values("cyst.component"),
        values("cyst.component_change"),
    ):
        yield ExamInput(
            nodules=(
                lesion(
                    "cyst",
                    cyst_type=kind,
                    cyst_change=change,
                    cyst_component=part,
                    cyst_component_change=part_change,
                ),
            )
        )


@EACH_PACK
def test_the_engine_fires_only_rules_its_pack_names(pack: Pack) -> None:
    named = {RuleId(i) for i in pack.row_ids} | pack.awaiting_review | ENGINE_INFERENCES
    proposed = set()
    for exam in _sweep(pack):
        result = assess_exam(exam, pack.rules)
        fired = {*result.rules, *(r for a in result.nodules for r in a.rules)}
        assert fired <= named, exam
        proposed |= fired & pack.awaiting_review
        # a result that rests on a proposal always says so
        (a,) = result.nodules
        assert set(a.rules) & pack.awaiting_review <= set(result.awaiting_review), exam
    # the proposals about a lesion are all in use (P6 and P7 are about the exam)
    assert proposed == pack.awaiting_review - {RuleId.P6, RuleId.P7}
