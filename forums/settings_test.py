"""Settings for the tests: small SQLite files, nothing goes to other servers."""
import os
import tempfile

os.environ.setdefault('SECRET_KEY', 'only-for-tests-' + 'x' * 40)
os.environ.setdefault('DEBUG', 'False')

from forums.settings import *  # noqa: E402,F401,F403

_folder = tempfile.mkdtemp(prefix='forums-tests-')
DATABASES = {
    name: {'ENGINE': 'django.db.backends.sqlite3', 'NAME': os.path.join(_folder, name + '.sqlite3')}
    for name in ('default', 'spoken')
}
CACHES = {'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}}
EMAIL_BACKEND = 'django.core.mail.backends.locmem.EmailBackend'
SOCIAL_WEBHOOK_URL = ''
ALLOWED_HOSTS = ['*']
SECURE_SSL_REDIRECT = False
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = False
COMPRESS_ENABLED = False
COMPRESS_OFFLINE = False
