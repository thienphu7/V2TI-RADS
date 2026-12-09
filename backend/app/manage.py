"""Database commands (ADR 0006).

  python -m app.manage migrate       apply pending migrations (make migrate)
  python -m app.manage reset-demo    migrate, empty every table, reseed the demo (make reset-demo)
  python -m app.manage edit-rate     physicians' edit rate on finalized cases, per pipeline (CSV)

All use V2R_DATABASE_URL. Run from the repository root or inside the API container.
"""

import argparse
import csv
import logging
import sys

from sqlalchemy import delete

from app.adapters.storage import migrations
from app.adapters.storage.sql import SqlStore
from app.adapters.storage.tables import (
    patient_access_log,
    patients,
    report_events,
    reports,
    templates,
)
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.services.edit_rate import edit_rates
from app.services.reports import ReportService, load_builtin_templates, load_rules
from app.services.seed import seed_demo

logger = logging.getLogger(__name__)


def migrate(store: SqlStore) -> None:
    """Bring the schema to the latest migration."""
    migrations.upgrade(store.engine)
    logger.info("Database schema at %s", migrations.current_revision(store.engine))


def reset_demo(store: SqlStore, settings: Settings) -> None:
    """Delete all patients, cases, audit entries and custom templates, then seed the demo."""
    migrate(store)
    with store.engine.begin() as conn:
        for table in (patient_access_log, report_events, reports, templates, patients):
            conn.execute(delete(table))
    rules = load_rules(settings.department_rules)
    service = ReportService(store, rules, load_builtin_templates(settings.templates_dir))
    seed_demo(store, service)
    logger.info("Demo data restored: %d cases", store.count_reports())


def edit_rate(store: SqlStore, settings: Settings) -> None:
    """Print the edit rate of finalized cases per ASR and SLM pipeline, as CSV on stdout."""
    rules = load_rules(settings.department_rules)
    service = ReportService(store, rules, load_builtin_templates(settings.templates_dir))
    rows = edit_rates(service, store.list_reports())
    if not rows:
        logger.info("No finalized case with a transcript yet")
        return
    w = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)


def main(argv: list[str] | None = None) -> None:
    """Command-line entry point."""
    parser = argparse.ArgumentParser(prog="python -m app.manage", description=__doc__)
    parser.add_argument("command", choices=["migrate", "reset-demo", "edit-rate"])
    args = parser.parse_args(argv)
    settings = get_settings()
    configure_logging(settings.log_level)
    store = SqlStore.from_url(settings.database_url)
    try:
        if args.command == "migrate":
            migrate(store)
        elif args.command == "edit-rate":
            edit_rate(store, settings)
        else:
            reset_demo(store, settings)
    finally:
        store.close()


if __name__ == "__main__":
    main()
