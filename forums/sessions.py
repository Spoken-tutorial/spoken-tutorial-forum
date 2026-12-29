"""
Sessions in the database, like django.contrib.sessions.backends.db, but stored in the form of Django 2.2.

So nobody has to log in again because of the change from Django 2.2 to 5.2 (December 2026), and the old version can still
read all sessions if it is needed again. When this is no longer necessary, use Django's own form: remove encode() here, and
two weeks later (the life of a session) the whole file, SESSION_ENGINE in the settings and get_session_auth_fallback_hash in
spoken_auth/models.py.
"""
import base64
import json

from django.contrib.sessions.backends.db import SessionStore as DatabaseSessionStore
from django.utils.crypto import constant_time_compare, salted_hmac


def _signature(content):
    return salted_hmac('django.contrib.sessionsSessionStore', content).hexdigest()


class SessionStore(DatabaseSessionStore):

    def encode(self, session_dict):
        content = self.serializer().dumps(session_dict)
        return base64.b64encode(_signature(content).encode() + b':' + content).decode()

    def decode(self, session_data):
        if ':' in session_data:     # Django's own form of today; the one of 2.2 is plain base64
            return super().decode(session_data)
        try:
            signature, content = base64.b64decode(session_data).split(b':', 1)
            if constant_time_compare(signature.decode(), _signature(content)):
                return json.loads(content)
        except ValueError:
            pass
        return {}
