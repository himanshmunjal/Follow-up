"""Initial schema, written out so later changes to the models cannot alter it."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "001"
down_revision = None
doc = sa.JSON().with_variant(JSONB, "postgresql")


def sid():
    return sa.Column(
        "sid",
        sa.String,
        sa.ForeignKey("sessions.id", ondelete="CASCADE"),
        primary_key=True,
    )


def upgrade():
    op.create_table(
        "interviews",
        sa.Column("id", sa.String, primary_key=True),
        sa.Column("owner", sa.String),
        sa.Column("rubric", doc),
    )
    op.create_table(
        "sessions",
        sa.Column("id", sa.String, primary_key=True),
        sa.Column("role", sa.String, sa.ForeignKey("interviews.id")),
        sa.Column("ref", sa.String),
        sa.Column("invite", sa.String, unique=True),
        sa.Column("cookie", sa.String, unique=True),
        sa.Column("created", sa.Float),
        sa.Column("state", doc),
    )
    op.create_table(
        "turns",
        sid(),
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("data", doc),
    )
    op.create_table(
        "jobs",
        sid(),
        sa.Column("revision", sa.Integer, primary_key=True),
        sa.Column("lease", sa.Float),
        sa.Column("tries", sa.Integer),
        sa.Column("result", doc, nullable=True),
    )
    op.create_table(
        "evidence",
        sid(),
        sa.Column("turn", sa.Integer, primary_key=True),
        sa.Column("start", sa.Integer, primary_key=True),
        sa.Column("end", sa.Integer),
        sa.ForeignKeyConstraint(
            ["sid", "turn"], ["turns.sid", "turns.id"], ondelete="CASCADE"
        ),
    )
    op.create_table(
        "reviews",
        sid(),
        sa.Column("at", sa.Float, primary_key=True),
        sa.Column("record", doc),
    )


def downgrade():
    for name in ("reviews", "evidence", "jobs", "turns", "sessions", "interviews"):
        op.drop_table(name)
