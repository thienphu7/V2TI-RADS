"""One-time copies for reports finalized before a version kept what was signed.

Run at every start, in this order: templates, extractions, views (each builds on the one before).
"""

from app.core.errors import ReportTemplateMissingError
from app.messages.vi import AUDIT
from app.schemas.reports import NewEvent, ReportStatus
from app.services.interfaces import ReportStore
from app.services.rads.registry import RadsRegistry
from app.services.reports.derivation import Derivation, freeze
from app.services.reports.templates import ReportTemplates


class LegacyReports:
    """Gives early finalized reports the copies later ones are signed with."""

    def __init__(
        self,
        store: ReportStore,
        systems: RadsRegistry,
        templates: ReportTemplates,
        derivation: Derivation,
    ) -> None:
        """Wire the store and the parts that rebuild a report."""
        self._store = store
        self._systems = systems
        self._templates = templates
        self._derivation = derivation

    def freeze_templates(self) -> int:
        """Keep reports finalized before template copies existed from changing any further.

        Their template may already have been edited since they were signed, so the copy is the
        template as it is now, not necessarily the signed version; the event says so. Reports
        whose template is gone are left as they are (see ReportTemplateMissingError). Safe to
        run on every start: reports that already have a copy are skipped.

        Returns:
            How many reports received a copy.
        """
        frozen = 0
        for report in self._store.list_reports():
            if report.status is not ReportStatus.FINALIZED or self._templates.copy_of(report):
                continue
            if not self._systems.of_report(report.form_id).custom_templates:
                continue  # signed with its copy from the start
            current = self._templates.current(report)
            if current is None:
                continue
            self._templates.keep_copy(report, current)
            self._store.save_report(
                report,
                [
                    NewEvent(
                        kind="template_frozen",
                        summary=AUDIT["template_frozen"].format(template=current.name),
                        payload={"template_id": current.id},
                    )
                ],
            )
            frozen += 1
        return frozen

    def freeze_extractions(self) -> int:
        """Keep reports finalized before extractions were kept from changing any further.

        Their extraction is the one today's rules produce, which may already differ from what
        was read when they were signed; the event says so. Safe to run on every start: reports
        that already have one are skipped.

        Returns:
            How many reports received a frozen extraction.
        """
        frozen = 0
        for report in self._store.list_reports():
            if report.status is not ReportStatus.FINALIZED or report.state.finalized_extraction:
                continue
            extraction, _, _ = self._derivation.derive(report)
            report.state.finalized_extraction = freeze(extraction)
            event = NewEvent(kind="extraction_frozen", summary=AUDIT["extraction_frozen"])
            self._store.save_report(report, [event])
            frozen += 1
        return frozen

    def freeze_views(self) -> int:
        """Keep reports finalized before their view was kept from changing any further.

        Their view is the one today's rules and wording produce, which may already differ from
        what was signed; the event says so. Run after the template and extraction copies, so the
        view is built from those. Reports whose template is gone are left as they are (their
        text cannot be rebuilt). Safe to run on every start: reports that already have one are
        skipped.

        Returns:
            How many reports received a kept view.
        """
        frozen = 0
        for report in self._store.list_reports():
            if report.status is not ReportStatus.FINALIZED or report.state.finalized_view:
                continue
            try:
                report.state.finalized_view = self._derivation.build(report)
            except ReportTemplateMissingError:
                continue
            event = NewEvent(kind="view_frozen", summary=AUDIT["view_frozen"])
            self._store.save_report(report, [event])
            frozen += 1
        return frozen
