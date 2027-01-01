"""TI-RADS (ACR 2017) as shared code uses it.

The only system whose dictation is also read by rules (ADR 0011): they answer at once, lend the
LLM's values the words they quote, and stand in while the LLM is off or after it failed.
"""

import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any, Literal

from app.adapters.asr.biasing import HOTWORDS
from app.domain.common.extraction_result import ExtractionResult, SegmentInput
from app.domain.common.fields import (
    manual_anchor,
    nodule_path_parts,
    spec_for,
)
from app.domain.common.issues import nodule_label
from app.domain.common.registry import FieldRegistry
from app.domain.common.text import with_digits
from app.domain.tirads.contract import to_contract
from app.domain.tirads.dictation.denial import denied_words
from app.domain.tirads.dictation.dictated_order import in_dictated_order
from app.domain.tirads.dictation.slm_merge import SlmSource, merge_slm
from app.domain.tirads.fields import GLAND_FIELDS, NODULE_FIELDS, OTHER_FIELDS, TIRADS_REGISTRY
from app.domain.tirads.findings import assess_nodule, is_non_mass
from app.domain.tirads.layout import TIRADS_LAYOUT, unit_of
from app.domain.tirads.render import (
    DEFAULT_LABELS,
    DEFAULT_PHRASES,
    ReportContext,
    default_labels,
    render_report,
)
from app.domain.tirads.rules import TiradsRules, rules_from_ontology
from app.domain.tirads.validation import (
    ReportFacts,
    check_nodule,
    check_report,
    completed_checks,
    denied_issues,
)
from app.forms import TIRADS_FORM_ID
from app.forms.tirads import get_ontology
from app.forms.tirads.prompt import extraction_request
from app.messages.tirads import ACR_REFERENCE, ACR_TERMS, FIELD_LABELS, OPTION_LABELS, PATH_LABELS
from app.messages.vi import AUDIT, SECTION_TITLES
from app.schemas.assessment import Issue
from app.schemas.extraction import TiradsExtraction
from app.schemas.findings import FieldState, FieldValue
from app.schemas.reports import NoduleView, Patient, ReportStatus, StoredReport
from app.schemas.templates import (
    AnyTemplate,
    AnyTemplateWrite,
    ReportTemplate,
    TemplateKind,
    TemplateWrite,
)
from app.services.interfaces import Extractor
from app.services.rads.base import (
    TRANSCRIPT_EVENTS,
    AnswerSlot,
    Assessed,
    Dictation,
    ExamCategory,
    Findings,
    LlmAnswer,
    LlmReader,
    Reading,
    SwitchCase,
    SystemView,
)

logger = logging.getLogger(__name__)

# a normal-template case moves here when the rules hear its first nodule
NODULE_TEMPLATE_ID = "nodule"
_ANSWER = AnswerSlot(TiradsExtraction, "extraction")
_REMOVED_LOBES = {
    "total": {"right", "left"},
    "right_lobectomy": {"right"},
    "left_lobectomy": {"left"},
}


def load_rules(department_rules: bool = True) -> TiradsRules:
    """The rule set built from the configured ontology, with or without department rules."""
    rules = rules_from_ontology(get_ontology(), department_rules)
    applied = ", ".join(f"{r.id} ({r.level})" for r in rules.fna_always) or "none, pure ACR"
    logger.info("department FNA rules: %s", applied)
    return rules


def _nothing_read(segments: Sequence[SegmentInput], extra_rules: Any = ()) -> ExtractionResult:
    return ExtractionResult(suggestions={}, nodule_ids=[], nodule_evidence={})


@dataclass(frozen=True)
class TiradsSystem:
    """The TI-RADS form: rule set in force, version of its prompt, templates and rule reader.

    ``slm_sole_source`` (ADR 0011): the LLM's answer alone fills the draft; the rules' values are
    shown only while the LLM is off or after it failed. False: the rules fill its gaps.
    """

    rules: TiradsRules
    prompt_version: str
    templates: Mapping[str, ReportTemplate]
    extractor: Extractor
    slm_sole_source: bool = True
    form_id: str = TIRADS_FORM_ID
    name: str = "TI-RADS"
    registry: FieldRegistry = TIRADS_REGISTRY
    answer: AnswerSlot = _ANSWER
    custom_templates: bool = True
    template_copy_key: Literal["template_snapshot"] = "template_snapshot"

    def without_reading(self) -> "TiradsSystem":
        """The same fields and report, with a dictation that is never read."""
        return replace(self, extractor=_nothing_read)

    # -- templates
    def custom_template(self, template_id: str, body: AnyTemplateWrite) -> ReportTemplate:
        """The template as it was sent."""
        assert isinstance(body, TemplateWrite)
        return ReportTemplate(id=template_id, builtin=False, **body.model_dump())

    def default_labels(self, template: AnyTemplate) -> Mapping[str, str]:
        """Names of the default phrases, with the template's own organ sections."""
        assert isinstance(template, ReportTemplate)
        return default_labels(template)

    def switch_target(self, case: SwitchCase) -> str | None:
        """The nodule template, once the rules hear a nodule in a normal case's transcript."""
        if case.trigger not in TRANSCRIPT_EVENTS:
            return None
        if case.template().kind != TemplateKind.NORMAL or NODULE_TEMPLATE_ID not in self.templates:
            return None
        return NODULE_TEMPLATE_ID if self._by_rules(case.dictation).nodule_ids else None

    # -- reading
    def keyterms(self) -> Sequence[str]:
        """The thyroid hotwords, as measured on the benchmark (ADR 0011)."""
        return HOTWORDS

    def reader(self) -> LlmReader:
        """The LLM request built from the ontology."""
        request = extraction_request(get_ontology(), self.prompt_version)
        return LlmReader(request, self.answer, level_shorthand=True, years=False)

    def _by_rules(self, dictation: Dictation) -> ExtractionResult:
        if dictation.signed is not None:
            return dictation.signed
        segments = [
            SegmentInput(id=s.id, text=s.text, at=s.started_at.isoformat())
            for s in dictation.transcript
        ]
        return self.extractor(segments, dictation.voice_rules())

    def read(self, dictation: Dictation, answer: LlmAnswer | None, waiting: bool) -> Reading:
        """The rules' reading merged with the LLM's.

        As sole source, a draft waiting for a new answer keeps showing the last one (the nodules
        stay where they are while the physician re-reads a part), or no values before the first;
        the rules never mix in.
        """
        rules = self._by_rules(dictation)
        if waiting and not self.slm_sole_source:
            return Reading(rules)
        if answer is None:
            return Reading(replace(rules, suggestions={}) if waiting else rules)
        assert isinstance(answer.content, TiradsExtraction)
        lines = [with_digits(s.text) for s in dictation.transcript]
        last = dictation.transcript[-1]
        merged, filled = merge_slm(
            rules,
            in_dictated_order(answer.content, lines),
            SlmSource(model=answer.model, segment_id=last.id, at=last.started_at.isoformat()),
            sole=self.slm_sole_source,
            denials=denied_words([s.text for s in dictation.transcript]),
        )
        return Reading(merged, filled)

    # -- scoring and report
    def assess(
        self,
        report: StoredReport,
        patient: Callable[[], Patient | None],
        fields: dict[str, FieldState],
        ids: list[int],
    ) -> Assessed:
        """ACR points, level and recommendation of each nodule."""
        return Assessed({nid: assess_nodule(fields, nid, self.rules) for nid in ids})

    def exam_category(self, result: Mapping[str, Any]) -> ExamCategory:
        """None: TI-RADS has a level per nodule, not per exam."""
        return ExamCategory()

    def build_view(
        self,
        report: StoredReport,
        patient: Patient,
        template: AnyTemplate,
        found: Findings,
        stale_sections: list[str],
    ) -> SystemView:
        """Nodules and non-mass lesions, the thyroid report and its completeness checks."""
        assert isinstance(template, ReportTemplate)
        fields, ids, assessments = found.fields, found.ids, found.assessed.nodules
        state = report.state
        doc = render_report(
            ReportContext(
                template=template,
                patient=patient,
                order=report.order,
                fields=fields,
                nodule_ids=ids,
                assessments=assessments,
                section_edits=state.section_edits,
                section_formats=state.section_formats,
                confirmed_defaults=state.confirmed_defaults,
                computed_volumes=report.status is ReportStatus.FINALIZED
                and not state.volumes_dictated,
                omit_lymph_impression=report.status is ReportStatus.FINALIZED
                and not state.lymph_impression_printed,
            )
        )
        nodules: list[NoduleView] = []
        counters = {False: 0, True: 0}
        for nid in ids:
            kind = is_non_mass(fields, nid)
            counters[kind] += 1
            nodules.append(
                NoduleView(
                    id=nid,
                    index=counters[kind],
                    assessment=assessments[nid],
                    non_mass=kind,
                    anchor=found.extraction.nodule_anchors.get(nid, manual_anchor(nid)),
                )
            )
        names = {n.id: nodule_label(n.index, n.non_mass) for n in nodules}
        issues: list[Issue] = []
        for n in nodules:
            issues.extend(check_nodule(n.id, names[n.id], fields, n.assessment))
        held = denied_issues(found.extraction.denied, fields, names)
        # "chưa mô tả" would be wrong of a feature the dictation denies
        covered = {i.field for i in held}
        issues = [
            *held,
            *(i for i in issues if i.code != "MISSING_FEATURE" or i.field not in covered),
        ]
        procedure = fields["postop.procedure"].value
        facts = ReportFacts(
            fields=fields,
            nodule_ids=ids,
            defaults_in_use=doc.defaults_in_use,
            default_labels=default_labels(template),
            stale_sections=stale_sections,
            section_titles=SECTION_TITLES,
            clinical_diagnosis=report.order.clinical_diagnosis,
            template_name=template.name,
            template_is_normal=template.kind is TemplateKind.NORMAL,
            removed_lobes=_REMOVED_LOBES.get(str(procedure), set()),
        )
        issues.extend(check_report(facts))
        return SystemView(
            nodules=nodules,
            report=doc,
            issues=issues,
            done=completed_checks([(n.id, names[n.id], n.assessment) for n in nodules], facts),
            rules_version=self.rules.rules_version,
            extraction=to_contract(fields, ids),
        )

    # -- names
    def label(self, path: str) -> str:
        """Label of a concrete field path, from the ontology."""
        if path in PATH_LABELS:
            return PATH_LABELS[path]
        spec, parts = spec_for(path, self.registry), nodule_path_parts(path)
        unknown = parts[1] if parts else path  # a field an older version had
        return FIELD_LABELS.get(spec.key, unknown) if spec else unknown

    def describe(self, path: str, value: FieldValue) -> str:
        """A value as the audit trail and reminders print it."""
        spec = spec_for(path, self.registry)
        if value is None:
            return AUDIT["value_unknown"]
        if spec is None:
            return str(value)
        options = OPTION_LABELS.get(spec.key, {})
        if isinstance(value, list):
            return ", ".join(options.get(v, v) for v in value)
        if isinstance(value, dict):
            return " x ".join(f"{d:g}" for d in value.values() if d is not None) + " mm"
        if isinstance(value, str):
            return options.get(value, value)
        return str(value)

    def field_definitions(self) -> dict[str, Any]:
        """Labels, options, ACR terms, points and constraints, all from the ontology."""
        rules = self.rules
        onto = get_ontology()
        specs = {
            **GLAND_FIELDS,
            **{f"nodule.{k}": v for k, v in NODULE_FIELDS.items()},
            **OTHER_FIELDS,
        }
        out = {}
        for key, spec in specs.items():
            cat = spec.acr_category
            options = [
                {
                    "value": value,
                    "label": label,
                    "acr_term": ACR_TERMS.get(cat, {}).get(value) if cat else None,
                    "points": rules.points.get(cat, {}).get(value) if cat else None,
                }
                for value, label in OPTION_LABELS.get(spec.key, {}).items()
            ]
            out[key] = {
                "key": spec.key,
                "kind": spec.kind.value,
                "acr_category": cat,
                "label": PATH_LABELS.get(key) or FIELD_LABELS.get(spec.key, key),
                "options": options,
                "unit": unit_of(key, spec.kind.value),
            }
        return {
            "fields": out,
            # sections and rows of the findings column (domain/tirads/layout.py)
            "layout": TIRADS_LAYOUT,
            "acr_reference": ACR_REFERENCE,
            "rules_version": rules.rules_version,
            "ontology_version": f"{onto.ontology_version}+{onto.content_hash()}",
            "constraints": [
                {"id": c.id, "severity": c.severity, "source": c.source} for c in onto.constraints
            ],
            "tr_levels": [r.model_dump() for r in rules.tr_levels],
            "thresholds_mm": {k: v.model_dump() for k, v in rules.recommendations_mm.items()},
            # department FNA rules in force (empty when V2R_DEPARTMENT_RULES=off)
            "department_rules": [r.model_dump() for r in rules.fna_always],
            "follow_up_schedule": rules.follow_up_schedule,
            "default_phrases": DEFAULT_PHRASES,
            "default_labels": DEFAULT_LABELS,
        }
