"""Index the evaluator's queue scan."""

from alembic import op

revision = "002"
down_revision = "001"


def upgrade():
    op.create_index("jobs_lease", "jobs", ["lease"])


def downgrade():
    op.drop_index("jobs_lease", "jobs")
