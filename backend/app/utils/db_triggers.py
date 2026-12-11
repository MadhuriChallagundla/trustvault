"""Database trigger helpers enforcing append-only audit_logs."""

from sqlalchemy import text

PG_CREATE_FUNCTION_SQL = """
CREATE OR REPLACE FUNCTION prevent_audit_log_mutation()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'Audit logs are append-only and cannot be %.', LOWER(TG_OP);
END;
$$ LANGUAGE plpgsql;
"""

PG_DROP_UPDATE_TRIGGER_SQL = "DROP TRIGGER IF EXISTS trg_audit_logs_no_update ON audit_logs;"
PG_DROP_DELETE_TRIGGER_SQL = "DROP TRIGGER IF EXISTS trg_audit_logs_no_delete ON audit_logs;"
PG_DROP_FUNCTION_SQL = "DROP FUNCTION IF EXISTS prevent_audit_log_mutation();"

PG_CREATE_UPDATE_TRIGGER_SQL = """
CREATE TRIGGER trg_audit_logs_no_update
BEFORE UPDATE ON audit_logs
FOR EACH ROW
EXECUTE FUNCTION prevent_audit_log_mutation();
"""

PG_CREATE_DELETE_TRIGGER_SQL = """
CREATE TRIGGER trg_audit_logs_no_delete
BEFORE DELETE ON audit_logs
FOR EACH ROW
EXECUTE FUNCTION prevent_audit_log_mutation();
"""

MYSQL_DROP_UPDATE_TRIGGER_SQL = "DROP TRIGGER IF EXISTS trg_audit_logs_no_update"
MYSQL_DROP_DELETE_TRIGGER_SQL = "DROP TRIGGER IF EXISTS trg_audit_logs_no_delete"

MYSQL_CREATE_UPDATE_TRIGGER_SQL = """
CREATE TRIGGER trg_audit_logs_no_update
BEFORE UPDATE ON audit_logs
FOR EACH ROW
BEGIN
    SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Audit logs are append-only and cannot be updated.';
END
"""

MYSQL_CREATE_DELETE_TRIGGER_SQL = """
CREATE TRIGGER trg_audit_logs_no_delete
BEFORE DELETE ON audit_logs
FOR EACH ROW
BEGIN
    SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Audit logs are append-only and cannot be deleted.';
END
"""


def install_audit_triggers(connection) -> None:
    """Install BEFORE UPDATE / BEFORE DELETE triggers on audit_logs."""
    if connection.dialect.name == "postgresql":
        connection.execute(text(PG_CREATE_FUNCTION_SQL))
        connection.execute(text(PG_DROP_UPDATE_TRIGGER_SQL))
        connection.execute(text(PG_DROP_DELETE_TRIGGER_SQL))
        connection.execute(text(PG_CREATE_UPDATE_TRIGGER_SQL))
        connection.execute(text(PG_CREATE_DELETE_TRIGGER_SQL))
        return

    connection.execute(text(MYSQL_DROP_UPDATE_TRIGGER_SQL))
    connection.execute(text(MYSQL_DROP_DELETE_TRIGGER_SQL))
    connection.execute(text(MYSQL_CREATE_UPDATE_TRIGGER_SQL))
    connection.execute(text(MYSQL_CREATE_DELETE_TRIGGER_SQL))


def drop_audit_triggers(connection) -> None:
    """Drop append-only triggers on audit_logs (for migrations or tamper tests)."""
    if connection.dialect.name == "postgresql":
        connection.execute(text(PG_DROP_UPDATE_TRIGGER_SQL))
        connection.execute(text(PG_DROP_DELETE_TRIGGER_SQL))
        return

    connection.execute(text(MYSQL_DROP_UPDATE_TRIGGER_SQL))
    connection.execute(text(MYSQL_DROP_DELETE_TRIGGER_SQL))
