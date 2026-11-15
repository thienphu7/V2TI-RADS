"""Database tables. Alembic migrations (backend/migrations) are generated from this metadata.

Case state is stored as one JSON document per row because it is always read and written as a
whole; the columns next to it are the ones queried or sorted on. Documents are PostgreSQL `json`
(not `jsonb`): it keeps key order, which templates and overrides are shown in, and it can still
be queried with ->> in pgAdmin. Move to jsonb with a migration once a document needs an index.
"""

from sqlalchemy import (
    JSON,
    BigInteger,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Table,
)

# stable constraint names, so migrations can refer to them on every database
metadata = MetaData(
    naming_convention={
        "ix": "ix_%(table_name)s_%(column_0_N_name)s",
        "uq": "uq_%(table_name)s_%(column_0_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
        "pk": "pk_%(table_name)s",
    }
)

Document = JSON()
# BIGINT identity on PostgreSQL; SQLite only auto-increments an INTEGER primary key
EventId = BigInteger().with_variant(Integer(), "sqlite")

patients = Table(
    "patients",
    metadata,
    Column("id", String, primary_key=True),
    # the hospital patient identifier the physician types; one record per PID
    Column("pid", BigInteger, nullable=False, unique=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("body", Document, nullable=False),
)

# Who looked up or registered which patient record, when (ADR 0008). The PID typed is not
# stored for a failed lookup, only whether one was found.
patient_access_log = Table(
    "patient_access_log",
    metadata,
    Column("id", EventId, primary_key=True, autoincrement=True),
    Column("at", DateTime(timezone=True), nullable=False),
    Column("action", String(32), nullable=False),
    Column("patient_id", String, ForeignKey("patients.id"), nullable=True),
    Index(None, "patient_id"),
)

reports = Table(
    "reports",
    metadata,
    Column("id", String, primary_key=True),
    Column("patient_id", String, ForeignKey("patients.id"), nullable=False),
    Column("status", String(32), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    Column("body", Document, nullable=False),
    Index(None, "patient_id"),
    Index(None, "updated_at"),
)

report_events = Table(
    "report_events",
    metadata,
    Column("id", EventId, primary_key=True, autoincrement=True),
    Column("report_id", String, ForeignKey("reports.id"), nullable=False),
    Column("at", DateTime(timezone=True), nullable=False),
    Column("kind", String, nullable=False),
    Column("summary", String, nullable=False),
    Column("payload", Document, nullable=False),
    Index(None, "report_id", "id"),
)

templates = Table(
    "templates",
    metadata,
    Column("id", String, primary_key=True),
    Column("body", Document, nullable=False),
)

# A physician's voice profile. Its variants live in versions that are only ever inserted, so a
# report that records (profile, version) reads its transcript the same way forever.
voice_profiles = Table(
    "voice_profiles",
    metadata,
    Column("id", String, primary_key=True),
    Column("name", String, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)

voice_profile_versions = Table(
    "voice_profile_versions",
    metadata,
    Column("profile_id", String, ForeignKey("voice_profiles.id"), primary_key=True),
    Column("version", Integer, primary_key=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("body", Document, nullable=False),
)
