"""ACR TI-RADS rule set used by scoring; built from the ontology (data/ontology/tirads.yaml)."""

from pydantic import BaseModel, ConfigDict, Field

from app.forms.tirads import Ontology


class LevelRange(BaseModel):
    """Total-points range of one TR level."""

    model_config = ConfigDict(frozen=True)

    level: str
    min_points: int
    max_points: int | None


class SizeThresholds(BaseModel):
    """Largest-dimension thresholds (mm) for FNA and follow-up."""

    model_config = ConfigDict(frozen=True)

    fna_min: float | None
    follow_up_min: float | None


class FnaAlwaysRule(BaseModel):
    """FNA whatever the size for this level (at these locations; empty = anywhere)."""

    model_config = ConfigDict(frozen=True)

    id: str
    level: str
    locations: list[str] = Field(default_factory=list)
    reason: str


class ExemptCompositions(BaseModel):
    """Compositions scored 0 without adding other categories (cystic, spongiform)."""

    model_config = ConfigDict(frozen=True)

    values: list[str]


class UndescribedDefaults(BaseModel):
    """Values used for categories the physician does not describe on some nodule types."""

    model_config = ConfigDict(frozen=True)

    applies_to: list[dict[str, str]] = Field(default_factory=list)
    values: dict[str, str | list[str]] = Field(default_factory=dict)

    def applies(self, attributes: dict[str, str | None]) -> bool:
        """Whether a nodule with these attributes uses the defaults."""
        return any(
            all(attributes.get(k) == v for k, v in match.items()) for match in self.applies_to
        )


class TiradsRules(BaseModel):
    """ACR TI-RADS rule set."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    rules_version: str
    source: str
    points: dict[str, dict[str, int]]
    echogenic_foci_additive: bool = True
    exempt_compositions: ExemptCompositions
    undescribed_defaults: UndescribedDefaults = UndescribedDefaults()
    tr_levels: list[LevelRange]
    recommendations_mm: dict[str, SizeThresholds]
    follow_up_schedule: dict[str, str] = Field(default_factory=dict)
    fna_always: list[FnaAlwaysRule] = Field(default_factory=list)

    def level_for(self, total: int) -> str | None:
        """TR level for a points total."""
        for r in self.tr_levels:
            if total >= r.min_points and (r.max_points is None or total <= r.max_points):
                return r.level
        return None


def rules_from_ontology(onto: Ontology, department_rules: bool = True) -> TiradsRules:
    """Scoring view of the ontology: points per value, levels, thresholds and defaults.

    ``department_rules=False`` leaves out the department FNA rules (``scoring.fna_always``),
    so every recommendation follows ACR TI-RADS 2017 alone.
    """
    sc = onto.scoring
    return TiradsRules(
        rules_version=onto.standard.rules_version,
        source=onto.standard.source,
        points=onto.points(),
        echogenic_foci_additive=sc.echogenic_foci_additive,
        exempt_compositions=ExemptCompositions(values=list(sc.exempt_compositions.values)),
        undescribed_defaults=UndescribedDefaults(
            applies_to=[dict(m) for m in sc.undescribed_defaults.applies_to],
            values={
                k: v if isinstance(v, str) else list(v)
                for k, v in sc.undescribed_defaults.values.items()
            },
        ),
        tr_levels=[
            LevelRange(level=t.level, min_points=t.min_points, max_points=t.max_points)
            for t in sc.tr_levels
        ],
        recommendations_mm={
            k: SizeThresholds(fna_min=v.fna_min, follow_up_min=v.follow_up_min)
            for k, v in sc.recommendations_mm.items()
        },
        follow_up_schedule=dict(sc.follow_up_schedule),
        fna_always=[
            FnaAlwaysRule(id=r.id, level=r.level, locations=list(r.locations), reason=r.reason)
            for r in sc.fna_always.rules
            if department_rules
        ],
    )
