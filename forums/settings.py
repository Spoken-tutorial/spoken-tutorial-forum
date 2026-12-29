"""
Django settings of the Spoken Tutorial Forums
(forums.spoken-tutorial.org and forums.edupyramids.in).

Passwords and keys are not kept here: they are read from the file .env beside
manage.py (an example is in .env.example). To change a setting for one
installation only, create forums/local_settings.py.

https://docs.djangoproject.com/en/5.2/ref/settings/
"""
import os

from dotenv import load_dotenv

# Build paths inside the project like this: os.path.join(BASE_DIR, ...)
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

load_dotenv(os.getenv("FORUMS_ENV") or os.path.join(BASE_DIR, ".env"))


# reCAPTCHA Settings

# v2, the box "I'm not a robot" when people without a role ask or answer
RECAPTCHA_SITE_KEY = os.getenv("RECAPTCHA_SITE_KEY")
RECAPTCHA_SECRET_KEY = os.getenv("RECAPTCHA_SECRET_KEY")

# v3, the invisible check before the long lists of questions (Django only knows settings in capital letters)
RECAPTCHA_V3_SITE_KEY = os.getenv("RECAPTCHA_SITE_KEY_v3")
RECAPTCHA_V3_SECRET_KEY = os.getenv("RECAPTCHA_SECRET_KEY_v3")

RECAPTCHA_VERIFY_URL = os.getenv("RECAPTCHA_VERIFY_URL") or "https://www.google.com/recaptcha/api/siteverify"

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = os.getenv("SECRET_KEY")

ADMINS = []

MANAGERS = ADMINS

# The accounts belong to the main site (spoken-tutorial.org). The forums only
# check passwords and never store a new one (see spoken_auth/backends.py), so
# this list only has to know every form that the main site uses.
PASSWORD_HASHERS = [
    'django.contrib.auth.hashers.PBKDF2PasswordHasher',
    'django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher',
    'spoken_auth.hashers.UnsaltedMD5PasswordHasher',
]


# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = os.getenv("DEBUG", "").lower() in ("true", "1", "yes")

ALLOWED_HOSTS = ['forums.spoken-tutorial.org', 'forums.edupyramids.in']

# Forms may only be sent from our own pages.
CSRF_TRUSTED_ORIGINS = ['https://' + host for host in ALLOWED_HOSTS]

# Other sites of the project: after the login people may be sent back to them.
TRUSTED_NEXT_HOSTS = [
    'spoken-tutorial.org', 'www.spoken-tutorial.org', 'edupyramids.in', 'www.edupyramids.in',
    'edupyramids.org', 'www.edupyramids.org', 'social.edupyramids.org',
]

# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.sites',
    'django.contrib.redirects',
    'website',
    'compressor',
    'widget_tweaks',
    'spoken_auth',
]

ROOT_URLCONF = 'forums.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [os.path.join(BASE_DIR, 'static')],  # templates
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'forums.context_processors.social_integration',
            ],
        },
    },
]

WSGI_APPLICATION = 'forums.wsgi.application'

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'website.middleware.FilterCaptchaGateMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

# for django.contrib.sites
SITE_ID = 1

# Database
# https://docs.djangoproject.com/en/5.2/ref/settings/#databases


def _database(name):
    return {
        'ENGINE': 'django.db.backends.mysql',
        'NAME': name,
        'USER': os.getenv("DB_USER"),
        'PASSWORD': os.getenv("DB_PASSWORD"),
        'HOST': os.getenv("DB_HOST", ""),  # Empty for localhost through the socket file.
        'PORT': os.getenv("DB_PORT", ""),
        # Keep connections open for a minute instead of two new ones for every page.
        'CONN_MAX_AGE': 60,
        'CONN_HEALTH_CHECKS': True,
    }


DATABASES = {
    'default': _database(os.getenv("DB")),          # questions, answers, sessions
    'spoken': _database(os.getenv("SPOKEN_DB")),    # main site: accounts, groups, FOSS, tutorials
}

DATABASE_ROUTERS = ['spoken_auth.routers.DrupalAuthRouter']

# Keep the existing integer primary keys.
DEFAULT_AUTO_FIELD = 'django.db.models.AutoField'

# Accounts and login

AUTH_USER_MODEL = 'spoken_auth.Users'
AUTHENTICATION_BACKENDS = ['spoken_auth.backends.DrupalAuthBackend']
LOGIN_URL = '/accounts/login/'

# Sessions that began on Django 2.2 stay valid.
SESSION_ENGINE = 'forums.sessions'

# Both addresses are only reachable over https.
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = not DEBUG

# Newer Django sends stricter headers by default. These keep the pages as they were:
X_FRAME_OPTIONS = 'SAMEORIGIN'
SECURE_REFERRER_POLICY = 'strict-origin-when-cross-origin'
SECURE_CROSS_ORIGIN_OPENER_POLICY = None

# Internationalization

LANGUAGE_CODE = 'en-us'

TIME_ZONE = 'Asia/Kolkata'

USE_I18N = True

USE_TZ = True

# Static files (CSS, JavaScript, Images)
#
# The sources are in static/ (together with the templates). "manage.py collectstatic"
# and "manage.py compress" copy them to STATIC_ROOT, which nginx serves as /static/.

STATIC_URL = '/static/'

STATIC_ROOT = os.getenv("STATIC_ROOT") or os.path.join(BASE_DIR, 'staticfiles')

STATICFILES_DIRS = [os.path.join(BASE_DIR, 'static')]

STATICFILES_FINDERS = [
    'django.contrib.staticfiles.finders.FileSystemFinder',
    'django.contrib.staticfiles.finders.AppDirectoriesFinder',
    'compressor.finders.CompressorFinder',
]

COMPRESS_ENABLED = True
# The joined css and js files are made once by "manage.py compress", not while a page is shown.
COMPRESS_OFFLINE = not DEBUG
COMPRESS_FILTERS = {
    'css': ['compressor.filters.css_default.CssAbsoluteFilter', 'compressor.filters.cssmin.rCSSMinFilter'],
    'js': ['compressor.filters.jsmin.rJSMinFilter'],
}

# Cache

CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.memcached.PyMemcacheCache',
        'LOCATION': os.getenv("MEMCACHED") or '127.0.0.1:11211',  # not localhost: that is tried as ::1 first
        'TIMEOUT': 3600 * 24,
        'KEY_PREFIX': 'forums52',  # the entries of the version on Django 2.2 ("forums") cannot be read
        'OPTIONS': {
            # A missing memcached, or a value it does not take, must not stop the pages.
            'ignore_exc': True,
            # one cache object may be used by several threads at the same time
            'use_pooling': True,
            'connect_timeout': 1,
            'timeout': 1,
        },
    },
}

# Mail

EMAIL_BACKEND = os.getenv("EMAIL_BACKEND") or 'django.core.mail.backends.smtp.EmailBackend'
EMAIL_FILE_PATH = os.getenv("EMAIL_FILE_PATH")  # only for the file backend (tests)
EMAIL_TIMEOUT = 20

# Which HTML tags are allowed in bleach
BLEACH_ALLOWED_TAGS = ['p', 'b', 'i', 'u', 'em', 'strong', 'br', 'div']

# Videos of the main site, for the length of a tutorial
VIDEO_PATH = os.getenv("VIDEO_PATH")

# Spoken Social: login from there, and notes about new questions and answers to there
FORUM_SSO_SECRET = os.getenv("FORUM_SSO_SECRET", "")
SOCIAL_BASE_URL = (os.getenv("SOCIAL_BASE_URL") or "https://social.edupyramids.org").rstrip("/")
SOCIAL_WEBHOOK_URL = os.getenv("SOCIAL_WEBHOOK_URL", "https://social.edupyramids.org/api/webhooks/forum")

# Messages go to the system journal: journalctl -u forums-web

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {'short': {'format': '%(levelname)s %(name)s: %(message)s'}},
    'handlers': {
        'journal': {'class': 'logging.StreamHandler', 'formatter': 'short'},
        'nothing': {'class': 'logging.NullHandler'},
    },
    'root': {'handlers': ['journal'], 'level': 'WARNING'},
    'loggers': {
        'django': {'handlers': ['journal'], 'level': 'WARNING', 'propagate': False},
        'django.request': {'handlers': ['journal'], 'level': 'ERROR', 'propagate': False},
        # robots that ask with a wrong name
        'django.security.DisallowedHost': {'handlers': ['nothing'], 'propagate': False},
    },
}

try:
    from .local_settings import *  # noqa
except ImportError:
    pass
