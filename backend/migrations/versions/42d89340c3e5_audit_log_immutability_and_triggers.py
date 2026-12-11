"""Audit log immutability and triggers

Revision ID: 42d89340c3e5
Revises: 906121164d09
Create Date: 2026-12-11 13:00:22.366145

"""
from alembic import op
import sqlalchemy as sa

from app.utils.db_triggers import drop_audit_triggers, install_audit_triggers


# revision identifiers, used by Alembic.
revision = '42d89340c3e5'
down_revision = '906121164d09'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('audit_logs', schema=None) as batch_op:
        batch_op.drop_constraint('audit_logs_ibfk_1', type_='foreignkey')
        batch_op.drop_constraint('audit_logs_ibfk_2', type_='foreignkey')
        batch_op.create_foreign_key(
            'fk_audit_logs_actor_id', 'users', ['actor_id'], ['id'], ondelete='RESTRICT'
        )

    conn = op.get_bind()
    conn.execute(
        sa.text(
            "INSERT IGNORE INTO audit_chain_state (id, last_seq, last_hash) "
            "VALUES (1, 0, REPEAT('0', 64))"
        )
    )
    install_audit_triggers(conn)


def downgrade():
    conn = op.get_bind()
    drop_audit_triggers(conn)

    with op.batch_alter_table('audit_logs', schema=None) as batch_op:
        batch_op.drop_constraint('fk_audit_logs_actor_id', type_='foreignkey')
        batch_op.create_foreign_key(
            'audit_logs_ibfk_2', 'documents', ['document_id'], ['id'], ondelete='SET NULL'
        )
        batch_op.create_foreign_key(
            'audit_logs_ibfk_1', 'users', ['actor_id'], ['id'], ondelete='SET NULL'
        )
