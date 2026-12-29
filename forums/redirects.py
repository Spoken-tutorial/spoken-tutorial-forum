from django.conf import settings
from django.utils.http import url_has_allowed_host_and_scheme


def safe_next_url(request, url):
    """The address to go to after the login or the check: only our own sites, everything else becomes the home page."""
    url = (url or '').strip()
    if url_has_allowed_host_and_scheme(url, allowed_hosts={request.get_host(), *settings.ALLOWED_HOSTS, *settings.TRUSTED_NEXT_HOSTS}):
        return url
    return '/'
