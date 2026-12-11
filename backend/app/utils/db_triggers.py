"""MySQL trigger helpers enforcing append-only audit_logs at the database level."""

from sqlalchemy import text

DROP_UPDATE_TRIGGER_SQL = "DROP TRIGGER IF EXISTS trg_audit_logs_no_update"
DROP_DELETE_TRIGGER_SQL = "DROP TRIGGER IF EXISTS trg_audit_logs_no_delete"

CREATE_UPDATE_TRIGGER_SQL = """
CREATE TRIGGER trg_audit_logs_no_update
BEFORE UPDATE ON audit_logs
FOR EACH ROW
BEGIN
    SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Audit logs are append-only and cannot be updated.';
END
"""

CREATE_DELETE_TRIGGER_SQL = """
CREATE TRIGGER trg_audit_logs_no_delete
BEFORE DELETE ON audit_logs
FOR EACH ROW
BEGIN
    SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Audit logs are append-only and cannot be deleted.';
END
"""


def install_audit_triggers(connection) -> None:
    """Install MySQL BEFORE UPDATE / BEFORE DELETE triggers on audit_logs."""
    connection.execute(text(DROP_UPDATE_TRIGGER_SQL))
    connection.execute(text(DROP_DELETE_TRIGGER_SQL))
    connection.execute(text(CREATE_UPDATE_TRIGGER_SQL))
    connection.execute(text(CREATE_DELETE_TRIGGER_SQL))


def drop_audit_triggers(connection) -> None:
    """Drop MySQL append-only triggers on audit_logs (for migrations or tamper tests)."""
    connection.execute(text(DROP_UPDATE_TRIGGER_SQL))
    connection.execute(text(DROP_DELETE_TRIGGER_SQL))
