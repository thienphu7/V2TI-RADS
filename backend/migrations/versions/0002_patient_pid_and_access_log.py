"""Patient PID column (unique) and the patient access log.

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-12
"""

import json
from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add patients.pid and created_at (filled from the stored records), and the access log."""
    with op.batch_alter_table("patients") as batch:
        batch.add_column(sa.Column("pid", sa.BigInteger(), nullable=True))
        batch.add_column(sa.Column("created_at", sa.DateTime(timezone=True), nullable=True))
    conn = op.get_bind()
    now = datetime.now(UTC)
    for patient_id, body in conn.execute(sa.text("SELECT id, body FROM patients")).all():
        record = json.loads(body) if isinstance(body, str) else body
        conn.execute(
            sa.text("UPDATE patients SET pid = :pid, created_at = :at WHERE id = :id"),
            {"pid": int(record["pid"]), "at": now, "id": patient_id},
        )
    with op.batch_alter_table("patients") as batch:
        batch.alter_column("pid", existing_type=sa.BigInteger(), nullable=False)
        batch.alter_column("created_at", existing_type=sa.DateTime(timezone=True), nullable=False)
        batch.create_unique_constraint(op.f("uq_patients_pid"), ["pid"])
    op.create_table(
        "patient_access_log",
        sa.Column(
            "id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("action", sa.String(length=32), nullable=False),
        sa.Column("patient_id", sa.String(), nullable=True),
        sa.ForeignKeyConstraint(
            ["patient_id"], ["patients.id"], name=op.f("fk_patient_access_log_patient_id_patients")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_patient_access_log")),
    )
    op.create_index(op.f("ix_patient_access_log_patient_id"), "patient_access_log", ["patient_id"])


def downgrade() -> None:
    """Drop the access log and the two patient columns."""
    op.drop_index(op.f("ix_patient_access_log_patient_id"), table_name="patient_access_log")
    op.drop_table("patient_access_log")
    with op.batch_alter_table("patients") as batch:
        batch.drop_constraint(op.f("uq_patients_pid"), type_="unique")
        batch.drop_column("created_at")
        batch.drop_column("pid")
