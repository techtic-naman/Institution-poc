"""The tables as they were when migrations were added. Never edit this file: add a new migration instead."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "ai_runs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("module", sa.String(length=30), nullable=False),
        sa.Column("record_id", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(length=30), nullable=False),
        sa.Column("model", sa.String(length=100), nullable=False),
        sa.Column("prompt_version", sa.String(length=100), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "app_settings",
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("value", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("name"),
    )
    op.create_table(
        "enquiries",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_channel", sa.String(length=30), nullable=False),
        sa.Column("referral_partner_name", sa.String(length=200), nullable=True),
        sa.Column("contact_name", sa.String(length=200), nullable=True),
        sa.Column("contact_email", sa.String(length=200), nullable=True),
        sa.Column("contact_phone", sa.String(length=50), nullable=True),
        sa.Column("contact_role", sa.String(length=30), nullable=True),
        sa.Column("exchange_type", sa.String(length=30), nullable=True),
        sa.Column("property_location", sa.String(length=200), nullable=True),
        sa.Column("estimated_value", sa.Integer(), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("expected_closing_date", sa.Date(), nullable=True),
        sa.Column("transaction_stage", sa.String(length=30), nullable=True),
        sa.Column("narrative", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("confirmed", JSON, nullable=False),
        sa.Column("edited_draft", sa.Text(), nullable=True),
        sa.Column("reviewed_by", sa.String(length=100), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "exchange_cases",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("exchange_type", sa.String(length=30), nullable=False),
        sa.Column("case_owner", sa.String(length=100), nullable=True),
        sa.Column("relinquished_transfer_date", sa.Date(), nullable=True),
        sa.Column("replacement_acquisition_date", sa.Date(), nullable=True),
        sa.Column("tax_return_due_date", sa.Date(), nullable=True),
        sa.Column("identification_status", sa.String(length=30), nullable=False),
        sa.Column("identification_received_date", sa.Date(), nullable=True),
        sa.Column("replacement_property_status", sa.String(length=30), nullable=False),
        sa.Column("open_tasks", JSON, nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("last_updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("evaluated_on", sa.Date(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "referral_partners",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("type", sa.String(length=30), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("email", sa.String(length=200), nullable=False),
        sa.Column("role", sa.String(length=30), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email"),
    )
    op.create_table(
        "audit_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("actor_id", sa.Integer(), nullable=True),
        sa.Column("actor_name", sa.String(length=100), nullable=False),
        sa.Column("entity", sa.String(length=30), nullable=False),
        sa.Column("entity_id", sa.Integer(), nullable=True),
        sa.Column("action", sa.String(length=50), nullable=False),
        sa.Column("details", JSON, nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "case_milestones",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("case_id", sa.Integer(), nullable=False),
        sa.Column("milestone_type", sa.String(length=30), nullable=False),
        sa.Column("description", sa.String(length=300), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("confirmed_at", sa.Date(), nullable=True),
        sa.ForeignKeyConstraint(["case_id"], ["exchange_cases.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_case_milestones_case_id", "case_milestones", ["case_id"])

    op.create_table(
        "deadline_calculations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("case_id", sa.Integer(), nullable=False),
        sa.Column("inputs", JSON, nullable=False),
        sa.Column("identification_deadline", sa.Date(), nullable=True),
        sa.Column("completion_deadline", sa.Date(), nullable=True),
        sa.Column("shortened", sa.Boolean(), nullable=False),
        sa.Column("basis", sa.Text(), nullable=False),
        sa.Column("rule_version", sa.String(length=50), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["exchange_cases.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_deadline_calculations_case_id", "deadline_calculations", ["case_id"])

    op.create_table(
        "deadline_overrides",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("case_id", sa.Integer(), nullable=False),
        sa.Column("field", sa.String(length=30), nullable=False),
        sa.Column("original_value", sa.Date(), nullable=True),
        sa.Column("override_value", sa.Date(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("rule_version", sa.String(length=50), nullable=False),
        sa.Column("user_name", sa.String(length=100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["exchange_cases.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_deadline_overrides_case_id", "deadline_overrides", ["case_id"])

    op.create_table(
        "enquiry_analyses",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("enquiry_id", sa.Integer(), nullable=False),
        sa.Column("model", sa.String(length=100), nullable=False),
        sa.Column("prompt_version", sa.String(length=100), nullable=False),
        sa.Column("classification", sa.String(length=40), nullable=False),
        sa.Column("confidence", sa.Double(), nullable=False),
        sa.Column("evidence_json", JSON, nullable=False),
        sa.Column("facts_json", JSON, nullable=False),
        sa.Column("fact_evidence_json", JSON, nullable=False),
        sa.Column("gaps_json", JSON, nullable=False),
        sa.Column("contradictions_json", JSON, nullable=False),
        sa.Column("warnings_json", JSON, nullable=False),
        sa.Column("actions_json", JSON, nullable=False),
        sa.Column("email_draft", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["enquiry_id"], ["enquiries.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_enquiry_analyses_enquiry_id", "enquiry_analyses", ["enquiry_id"])

    op.create_table(
        "exceptions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("case_id", sa.Integer(), nullable=False),
        sa.Column("rule_id", sa.String(length=10), nullable=False),
        sa.Column("severity", sa.String(length=30), nullable=False),
        sa.Column("problem_key", sa.String(length=300), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("handled_by", sa.String(length=100), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ai_explanation", sa.Text(), nullable=True),
        sa.Column("ai_action", sa.Text(), nullable=True),
        sa.Column("ai_prompt_version", sa.String(length=100), nullable=True),
        sa.Column("ai_generated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["case_id"], ["exchange_cases.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_exceptions_case_id", "exceptions", ["case_id"])


def downgrade() -> None:
    op.drop_index("ix_exceptions_case_id", "exceptions")

    op.drop_table("exceptions")
    op.drop_index("ix_enquiry_analyses_enquiry_id", "enquiry_analyses")

    op.drop_table("enquiry_analyses")
    op.drop_index("ix_deadline_overrides_case_id", "deadline_overrides")

    op.drop_table("deadline_overrides")
    op.drop_index("ix_deadline_calculations_case_id", "deadline_calculations")

    op.drop_table("deadline_calculations")
    op.drop_index("ix_case_milestones_case_id", "case_milestones")

    op.drop_table("case_milestones")
    op.drop_table("audit_events")
    op.drop_table("users")
    op.drop_table("referral_partners")
    op.drop_table("exchange_cases")
    op.drop_table("enquiries")
    op.drop_table("app_settings")
    op.drop_table("ai_runs")
