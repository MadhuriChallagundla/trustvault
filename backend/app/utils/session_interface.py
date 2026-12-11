"""Database-backed server-side Flask session interface (PostgreSQL)."""

import secrets
from datetime import timedelta

from flask.sessions import SessionInterface, SessionMixin
from werkzeug.datastructures import CallbackDict

from app.extensions import db
from app.models.user import utcnow_naive
from app.models.user_session import UserSession
from app.utils.security import sha256_hex


class ServerSideSession(CallbackDict, SessionMixin):
    """Server-side session dictionary tracking modification and rotation."""

    def __init__(self, initial=None, sid: str | None = None):
        def on_update(self):
            self.modified = True

        super().__init__(initial or {}, on_update)
        self.sid = sid
        self.modified = False
        self.regenerate = False


class MySQLSessionInterface(SessionInterface):
    """Store session payloads in MySQL and send only an opaque random ID in the cookie."""

    session_class = ServerSideSession

    def open_session(self, app, request):
        cookie_name = self.get_cookie_name(app)
        raw_sid = request.cookies.get(cookie_name)
        if not raw_sid:
            return self.session_class()

        token_hash = sha256_hex(raw_sid)
        now = utcnow_naive()
        record = UserSession.query.filter_by(
            token_hash=token_hash, is_revoked=False
        ).first()

        if record is None or record.expires_at <= now:
            return self.session_class()

        payload = dict(record.payload) if isinstance(record.payload, dict) else {}
        return self.session_class(initial=payload, sid=raw_sid)

    def save_session(self, app, session, response):
        cookie_name = self.get_cookie_name(app)
        domain = self.get_cookie_domain(app)
        path = self.get_cookie_path(app)

        if not session:
            if session.sid or session.modified:
                if session.sid:
                    UserSession.query.filter_by(
                        token_hash=sha256_hex(session.sid)
                    ).delete()
                    db.session.commit()
                response.delete_cookie(
                    cookie_name,
                    domain=domain,
                    path=path,
                    samesite=self.get_cookie_samesite(app),
                    secure=self.get_cookie_secure(app),
                    httponly=self.get_cookie_httponly(app),
                )
            return

        if not session.modified and not getattr(session, "regenerate", False):
            return

        lifetime = app.permanent_session_lifetime or timedelta(minutes=60)
        now = utcnow_naive()
        expires_at = now + lifetime
        payload = dict(session)
        user_id = payload.get("user_id")

        if getattr(session, "regenerate", False) and session.sid:
            UserSession.query.filter_by(token_hash=sha256_hex(session.sid)).delete()
            session.sid = None

        if session.sid is None:
            raw_sid = secrets.token_urlsafe(32)
            record = UserSession(
                token_hash=sha256_hex(raw_sid),
                user_id=user_id,
                payload=payload,
                is_revoked=False,
                expires_at=expires_at,
            )
            db.session.add(record)
            db.session.commit()
            session.sid = raw_sid
        else:
            record = UserSession.query.filter_by(
                token_hash=sha256_hex(session.sid), is_revoked=False
            ).first()
            if record is None:
                raw_sid = secrets.token_urlsafe(32)
                record = UserSession(
                    token_hash=sha256_hex(raw_sid),
                    user_id=user_id,
                    payload=payload,
                    is_revoked=False,
                    expires_at=expires_at,
                )
                db.session.add(record)
                session.sid = raw_sid
            else:
                record.user_id = user_id
                record.payload = payload
                record.expires_at = expires_at
            db.session.commit()

        response.set_cookie(
            cookie_name,
            session.sid,
            expires=self.get_expiration_time(app, session) if session.permanent else None,
            httponly=self.get_cookie_httponly(app),
            domain=domain,
            path=path,
            secure=self.get_cookie_secure(app),
            samesite=self.get_cookie_samesite(app),
        )
