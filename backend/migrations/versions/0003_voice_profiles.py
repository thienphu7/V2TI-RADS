"""Voice profiles and their insert-only versions.

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create voice_profiles and voice_profile_versions."""
    op.create_table(
        "voice_profiles",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_voice_profiles")),
    )
    op.create_table(
        "voice_profile_versions",
        sa.Column("profile_id", sa.String(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("body", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(
            ["profile_id"],
            ["voice_profiles.id"],
            name=op.f("fk_voice_profile_versions_profile_id_voice_profiles"),
        ),
        sa.PrimaryKeyConstraint("profile_id", "version", name=op.f("pk_voice_profile_versions")),
    )


def downgrade() -> None:
    """Drop the voice profile tables."""
    op.drop_table("voice_profile_versions")
    op.drop_table("voice_profiles")
