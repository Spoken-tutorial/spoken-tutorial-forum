from django.conf import settings

from forums.sso import SOCIAL_RETURN_SESSION_KEY, clean_next_url


def social_integration(request):
    base_url = (getattr(settings, 'SOCIAL_BASE_URL', '') or '').rstrip('/')
    if not base_url:
        return {
            'SOCIAL_BASE_URL': '',
            'SOCIAL_RETURN_URL': '',
        }

    raw_return_to = '/'
    if hasattr(request, 'session'):
        raw_return_to = request.session.get(SOCIAL_RETURN_SESSION_KEY, '/')

    return_path = clean_next_url(raw_return_to)
    return {
        'SOCIAL_BASE_URL': base_url,
        'SOCIAL_RETURN_URL': '{}{}'.format(base_url, return_path),
        'FORUM_BASE_URL': (getattr(settings, 'FORUM_BASE_URL', '') or '').rstrip('/'),
    }
