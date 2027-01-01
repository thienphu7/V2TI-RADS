"""Report templates: the built-in ones, the physicians' own, and the copy a report keeps."""

import json
import uuid
from pathlib import Path

from app.core.errors import (
    ReportTemplateMissingError,
    TemplateInvalidError,
    TemplateNotFoundError,
    TemplateReadOnlyError,
)
from app.forms.tirads import PACK_DIR
from app.schemas.reports import ReportStatus, StoredReport
from app.schemas.templates import AnyTemplate, AnyTemplateWrite, ReportTemplate
from app.services.interfaces import ReportStore
from app.services.rads.base import RadsSystem
from app.services.rads.registry import RadsRegistry


def load_builtin_templates(
    directory: str | Path = PACK_DIR / "templates",
) -> dict[str, ReportTemplate]:
    """Read built-in TI-RADS templates, from the form pack unless another folder is named."""
    out: dict[str, ReportTemplate] = {}
    for path in sorted(Path(directory).glob("*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        if "blocks" in raw:
            tpl = ReportTemplate.model_validate({**raw, "builtin": True})
            out[tpl.id] = tpl
    return out


def configured_templates(directory: str) -> dict[str, ReportTemplate]:
    """The TI-RADS templates of a deployment: those in V2R_TEMPLATES_DIR, else the form pack's."""
    return load_builtin_templates(directory) or load_builtin_templates()


class ReportTemplates:
    """The templates of every system in use, and the ones physicians saved."""

    def __init__(self, store: ReportStore, systems: RadsRegistry) -> None:
        """Read custom templates from ``store`` and built-in ones from the systems."""
        self._store = store
        self._systems = systems

    def all(self) -> list[AnyTemplate]:
        """Every template: built-in ones physicians can add to, theirs, then the packs' own."""
        return self._of(self._systems.active())

    def of_form(self, form_id: str) -> list[AnyTemplate]:
        """The templates of one form, even one no longer offered."""
        system = self._systems.get(form_id)
        return [t for t in self._of([system] if system else []) if t.form_id == form_id]

    def _of(self, systems: list[RadsSystem]) -> list[AnyTemplate]:
        return [
            *(t for s in systems if s.custom_templates for t in s.templates.values()),
            *self._store.list_templates(),
            *(t for s in systems if not s.custom_templates for t in s.templates.values()),
        ]

    def get(self, template_id: str) -> AnyTemplate:
        """One template, of any form (creating a report checks that its form is enabled)."""
        for tpl in self.all():
            if tpl.id == template_id:
                return tpl
        raise TemplateNotFoundError(f"Template {template_id} not found")

    def _refuse_pack_template(self, form_id: str | None, template_id: str | None) -> None:
        """A pack's templates come with it: none is made, changed or deleted here."""
        named = self._systems.get(form_id) if form_id else None
        for system in [*([named] if named else []), *self._systems.active()]:
            if not system.custom_templates and (
                system is named or (template_id is not None and template_id in system.templates)
            ):
                raise TemplateReadOnlyError(f"{system.name} templates come from the form pack")

    def _refuse_built_in(self, template_id: str) -> None:
        if any(template_id in s.templates for s in self._systems.active()):
            raise TemplateReadOnlyError("Built-in templates are read-only")

    def save(self, body: AnyTemplateWrite, template_id: str | None = None) -> AnyTemplate:
        """Create a custom template, or update one (built-ins are read-only)."""
        self._refuse_pack_template(body.form_id, template_id)
        if template_id is not None:
            self._refuse_built_in(template_id)
            if self.get(template_id).form_id != body.form_id:
                raise TemplateInvalidError("A template stays with the form it was made for")
        system = self._systems.of_report(body.form_id)
        tpl = system.custom_template(template_id or f"custom-{uuid.uuid4().hex[:8]}", body)
        self._store.save_template(tpl)
        if template_id is not None:
            self._drafts_changed(tpl)
        return tpl

    def _drafts_changed(self, template: AnyTemplate) -> None:
        """Save the drafts on a template again: their text changed, so their version must."""
        for report in self._store.list_reports():
            if report.template_id == template.id and report.status is ReportStatus.DRAFT:
                self.keep_copy(report, template)
                self._store.save_report(report)

    def delete(self, template_id: str) -> None:
        """Remove a custom template; reports that use it keep their copy of it."""
        self._refuse_pack_template(None, template_id)
        self._refuse_built_in(template_id)
        template = self.get(template_id)
        for report in self._store.list_reports():
            if report.template_id == template_id and report.status is ReportStatus.DRAFT:
                self.keep_copy(report, template)  # its latest version
                self._store.save_report(report)
        self._store.delete_template(template_id)

    def current(self, report: StoredReport) -> AnyTemplate | None:
        """The report's template as it is now; None when it no longer exists."""
        system = self._systems.of_report(report.form_id)
        built_in = system.templates.get(report.template_id)
        if built_in is not None or not system.custom_templates:
            return built_in
        custom = self._store.list_templates()
        return next((t for t in custom if t.id == report.template_id), None)

    def copy_of(self, report: StoredReport) -> AnyTemplate | None:
        """The copy kept in the report, if any."""
        copy: AnyTemplate | None = getattr(report.state, self._system(report).template_copy_key)
        return copy

    def keep_copy(self, report: StoredReport, template: AnyTemplate | None = None) -> None:
        """Copy the report's current template into it (a draft is saved, or it is signed)."""
        template = template or self.current(report)
        if template is not None:
            setattr(report.state, self._system(report).template_copy_key, template)

    def of(self, report: StoredReport) -> AnyTemplate:
        """Template a report is rendered with.

        A finalized report uses the copy taken when it was finalized. A draft uses the current
        template, or its last copy when the template has been deleted.
        """
        snapshot = self.copy_of(report)
        if report.status is ReportStatus.FINALIZED and snapshot is not None:
            return snapshot
        template = self.current(report) or snapshot
        if template is not None:
            return template
        raise ReportTemplateMissingError(
            f"Template {report.template_id} of report {report.id} no longer exists",
            {"report_id": report.id, "template_id": report.template_id},
        )

    def _system(self, report: StoredReport) -> RadsSystem:
        return self._systems.of_report(report.form_id)
