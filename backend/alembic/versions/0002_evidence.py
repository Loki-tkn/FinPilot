"""add tool_calls and chat_messages evidence columns

Revision ID: 0002_evidence
Revises: ebf58187980b
Create Date: 2026-11-30 16:50:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0002_evidence"
down_revision: Union[str, None] = "ebf58187980b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "chat_messages",
        sa.Column(
            "evidence",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
    )
    op.add_column(
        "chat_messages",
        sa.Column(
            "caveats",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
    )
    op.add_column(
        "chat_messages",
        sa.Column("verification", sa.JSON(), nullable=True),
    )
    op.add_column(
        "chat_messages",
        sa.Column("mode", sa.String(length=20), nullable=True),
    )

    op.create_table(
        "tool_calls",
        sa.Column("message_id", sa.String(length=36), nullable=False),
        sa.Column("tool_name", sa.String(length=80), nullable=False),
        sa.Column("args_json", sa.JSON(), nullable=False),
        sa.Column("result_json", sa.JSON(), nullable=False),
        sa.Column("truncated", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("evidence_ids", sa.JSON(), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["message_id"], ["chat_messages.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_tool_calls_message_created",
        "tool_calls",
        ["message_id", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_tool_calls_message_created", table_name="tool_calls")
    op.drop_table("tool_calls")
    op.drop_column("chat_messages", "mode")
    op.drop_column("chat_messages", "verification")
    op.drop_column("chat_messages", "caveats")
    op.drop_column("chat_messages", "evidence")
