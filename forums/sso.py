import logging
import uuid

import jwt
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.core.cache import cache
from django.db import IntegrityError, connections, router, transaction
from django.utils import timezone

logger = logging.getLogger(__name__)

SOCIAL_SSO_ISSUER = 'spoken-social'
SOCIAL_SSO_AUDIENCE = 'spoken-forums'
SOCIAL_SSO_ALGORITHM = 'HS256'
SOCIAL_RETURN_SESSION_KEY = 'social_return_to'
SOCIAL_SSO_VERIFIED_SESSION_KEY = 'social_sso_verified'
JTI_CACHE_TTL_SECONDS = 120


class SocialSSOError(Exception):
    """Raised when a Social SSO handoff token is invalid or cannot be processed."""

    def __init__(self, message, status_code=400):
        super(SocialSSOError, self).__init__(message)
        self.message = message
        self.status_code = status_code


def clean_next_url(raw_next):
    """Allow only safe local relative redirect paths on Forums."""
    if not raw_next:
        return '/'

    candidate = raw_next.strip()
    if not candidate or '\\' in candidate or '\r' in candidate or '\n' in candidate:
        return '/'

    if candidate.startswith('/') and not candidate.startswith('//'):
        return candidate

    return '/'


def verify_social_sso_token(token):
    """Validate the HS256 JWT issued by Spoken Social and prevent replay."""
    secret = getattr(settings, 'FORUM_SSO_SECRET', '') or ''
    if not secret:
        raise SocialSSOError('Social SSO is not configured.', status_code=500)

    if not token:
        raise SocialSSOError('Missing SSO token.', status_code=400)

    try:
        claims = jwt.decode(
            token,
            secret,
            algorithms=[SOCIAL_SSO_ALGORITHM],
            audience=SOCIAL_SSO_AUDIENCE,
            issuer=SOCIAL_SSO_ISSUER,
            options={'require': ['exp', 'iss', 'aud', 'email']},
        )
    except jwt.ExpiredSignatureError:
        raise SocialSSOError('SSO token has expired.', status_code=401)
    except jwt.InvalidTokenError as exc:
        logger.warning('Invalid Social SSO token: %s', exc)
        raise SocialSSOError('Invalid SSO token.', status_code=401)

    jti = claims.get('jti')
    if jti:
        cache_key = 'social_sso_jti:{}'.format(jti)
        if not cache.add(cache_key, 1, timeout=JTI_CACHE_TTL_SECONDS):
            # Memcached returns False both on key collision and when the daemon is down.
            if cache.get(cache_key) is not None:
                raise SocialSSOError('SSO token has already been used.', status_code=401)
            logger.warning('Cache backend unavailable for Social SSO jti replay guard')

    email = (claims.get('email') or '').strip().lower()
    if not email:
        raise SocialSSOError('SSO token missing email.', status_code=400)

    return claims


def _split_name(name):
    parts = (name or '').strip().split()
    if not parts:
        return '', ''
    if len(parts) == 1:
        return parts[0][:30], ''
    return parts[0][:30], ' '.join(parts[1:])[:50]     # the main site has room for 50 characters


def _build_unique_username(User, email, swayam_sub=''):
    """Prefer email when free; fall back to swayam_sub or a short random suffix."""
    candidates = [email[:100]]
    if swayam_sub:
        clean_sub = ''.join(c for c in str(swayam_sub) if c.isalnum() or c in ('_', '-'))
        if clean_sub:
            candidates.append('swayam_{}'.format(clean_sub)[:100])

    for candidate in candidates:
        if candidate and not User.objects.filter(username=candidate).exists():
            return candidate

    local_part = email.split('@')[0][:70] or 'social'
    for _ in range(5):
        candidate = '{}_{}'.format(local_part, uuid.uuid4().hex[:8])[:100]
        if not User.objects.filter(username=candidate).exists():
            return candidate

    return 'social_{}'.format(uuid.uuid4().hex[:16])[:100]


def _insert_user_record(User, username, email, name):
    """Insert a minimal auth_user row compatible with both SPOKEN_DB and local SQLite."""
    password_hash = make_password(None)
    first_name, last_name = _split_name(name)
    write_db = router.db_for_write(User)
    conn = connections[write_db]

    with conn.cursor() as cursor:
        cols = {col.name for col in conn.introspection.get_table_description(cursor, User._meta.db_table)}

    # SPOKEN_DB (spoken-website's Django auth_user) has extra NOT NULL columns that
    # spoken_auth.Users doesn't declare on the model; include them when present.
    extra_defaults = {
        'first_name': first_name,
        'last_name': last_name,
        'is_staff': False,
        'is_superuser': False,
        'date_joined': timezone.now(),
    }
    has_extra = any(col in cols for col in extra_defaults)

    if not has_extra:
        return User.objects.create(
            username=username,
            email=email,
            password=password_hash,
            is_active=True,
        )

    insert_cols = ['username', 'email', 'password', 'is_active']
    insert_vals = [username, email, password_hash, True]
    for col, val in extra_defaults.items():
        if col in cols:
            insert_cols.append(col)
            insert_vals.append(val)

    placeholders = ', '.join(['%s'] * len(insert_cols))
    col_sql = ', '.join(insert_cols)
    sql = 'INSERT INTO {} ({}) VALUES ({})'.format(User._meta.db_table, col_sql, placeholders)

    with transaction.atomic(using=write_db):
        with conn.cursor() as cursor:
            cursor.execute(sql, insert_vals)

    return User.objects.get(username=username)


def get_or_create_social_user(email, name='', swayam_sub=''):
    """Look up existing SPOKEN_DB user by email, or JIT-provision a minimal record."""
    User = get_user_model()
    normalized_email = (email or '').strip().lower()
    if not normalized_email:
        raise SocialSSOError('Email is required.', status_code=400)

    matches = list(User.objects.filter(email__iexact=normalized_email)[:2])
    if len(matches) > 1:
        logger.error('Multiple auth_user rows found for email=%s', normalized_email)
        raise SocialSSOError('Multiple accounts share this email address.', status_code=409)

    if len(matches) == 1:
        user = matches[0]
        if not user.is_active:
            raise SocialSSOError('User account is blocked.', status_code=403)
        return user, False

    username = _build_unique_username(User, normalized_email, swayam_sub=swayam_sub)
    try:
        user = _insert_user_record(User, username=username, email=normalized_email, name=name)
        return user, True
    except IntegrityError:
        existing = User.objects.filter(email__iexact=normalized_email).first()
        if existing:
            if not existing.is_active:
                raise SocialSSOError('User account is blocked.', status_code=403)
            return existing, False
        raise
