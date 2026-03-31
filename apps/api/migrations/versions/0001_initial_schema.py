"""initial schema

Revision ID: 0001
Revises:
Create Date: 2026-03-31 00:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
import sqlmodel
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "project",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sqlmodel.AutoString(), nullable=False),
        sa.Column("prompt", sqlmodel.AutoString(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "uploading",
                "analyzing",
                "separating",
                "planning",
                "remixing",
                "evaluating",
                "complete",
                "failed",
                name="projectstatus",
            ),
            nullable=False,
        ),
        sa.Column("original_filename", sqlmodel.AutoString(), nullable=False),
        sa.Column("bpm", sa.Float(), nullable=True),
        sa.Column("key", sqlmodel.AutoString(), nullable=True),
        sa.Column("time_signature", sqlmodel.AutoString(), nullable=True),
        sa.Column("current_iteration", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "track",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("name", sqlmodel.AutoString(), nullable=False),
        sa.Column(
            "type",
            sa.Enum("original", "stem", "generated", "processed", name="tracktype"),
            nullable=False,
        ),
        sa.Column("file_path", sqlmodel.AutoString(), nullable=False),
        sa.Column("waveform_path", sqlmodel.AutoString(), nullable=True),
        sa.Column("duration", sa.Float(), nullable=True),
        sa.Column("volume_db", sa.Float(), nullable=False),
        sa.Column("pan", sa.Float(), nullable=False),
        sa.Column("mute", sa.Boolean(), nullable=False),
        sa.Column("solo", sa.Boolean(), nullable=False),
        sa.Column("iteration", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["project.id"]),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "evaluation",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("iteration", sa.Integer(), nullable=False),
        sa.Column("objective_scores", sa.JSON(), nullable=True),
        sa.Column("subjective_scores", sa.JSON(), nullable=True),
        sa.Column("feedback", sqlmodel.AutoString(), nullable=True),
        sa.Column("passed", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["project.id"]),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "remix_plan",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("iteration", sa.Integer(), nullable=False),
        sa.Column("plan_json", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["project.id"]),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("remix_plan")
    op.drop_table("evaluation")
    op.drop_table("track")
    op.drop_table("project")
    op.execute("DROP TYPE IF EXISTS projectstatus")
    op.execute("DROP TYPE IF EXISTS tracktype")
