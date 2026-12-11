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
    conn = op.get_bind()
    dialect = conn.dialect.name

    if dialect == 'postgresql':
        inspector = sa.inspect(conn)
        fk_names = [
            fk['name']
            for fk in inspector.get_foreign_keys('audit_logs')
            if fk.get('name')
        ]
        with op.batch_alter_table('audit_logs', schema=None) as batch_op:
            for fk_name in fk_names:
                batch_op.drop_constraint(fk_name, type_='foreignkey')
            batch_op.create_foreign_key(
                'fk_audit_logs_actor_id', 'users', ['actor_id'], ['id'], ondelete='RESTRICT'
            )

        conn.execute(
            sa.text(
                "INSERT INTO audit_chain_state (id, last_seq, last_hash) "
                "VALUES (1, 0, REPEAT('0', 64)) "
                "ON CONFLICT (id) DO NOTHING"
            )
        )
        install_audit_triggers(conn)
        return

    with op.batch_alter_table('audit_logs', schema=None) as batch_op:
        batch_op.drop_constraint('audit_logs_ibfk_1', type_='foreignkey')
        batch_op.drop_constraint('audit_logs_ibfk_2', type_='foreignkey')
        batch_op.create_foreign_key(
            'fk_audit_logs_actor_id', 'users', ['actor_id'], ['id'], ondelete='RESTRICT'
        )

    conn.execute(
        sa.text(
            "INSERT IGNORE INTO audit_chain_state (id, last_seq, last_hash) "
            "VALUES (1, 0, REPEAT('0', 64))"
        )
    )
    install_audit_triggers(conn)


def downgrade():
    conn = op.get_bind()
    dialect = conn.dialect.name
    drop_audit_triggers(conn)

    if dialect == 'postgresql':
        with op.batch_alter_table('audit_logs', schema=None) as batch_op:
            batch_op.drop_constraint('fk_audit_logs_actor_id', type_='foreignkey')
            batch_op.create_foreign_key(
                'audit_logs_document_id_fkey', 'documents', ['document_id'], ['id'], ondelete='SET NULL'
            )
            batch_op.create_foreign_key(
                'audit_logs_actor_id_fkey', 'users', ['actor_id'], ['id'], ondelete='SET NULL'
            )
        return

    with op.batch_alter_table('audit_logs', schema=None) as batch_op:
        batch_op.drop_constraint('fk_audit_logs_actor_id', type_='foreignkey')
        batch_op.create_foreign_key(
            'audit_logs_ibfk_2', 'documents', ['document_id'], ['id'], ondelete='SET NULL'
        )
        batch_op.create_foreign_key(
            'audit_logs_ibfk_1', 'users', ['actor_id'], ['id'], ondelete='SET NULL'
        )
