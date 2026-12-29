from django.conf import settings
from django.shortcuts import render

VERIFIED_COOKIE = 'forums_verified'
VERIFIED_SALT = 'website.middleware.FilterCaptchaGateMiddleware'
VERIFIED_AGE = 14 * 24 * 3600


def remember_verified(response):
    """The visitor has passed the check: let him in for two weeks."""
    response.set_signed_cookie(VERIFIED_COOKIE, '1', salt=VERIFIED_SALT, max_age=VERIFIED_AGE,
                               secure=settings.SESSION_COOKIE_SECURE, httponly=True, samesite='Lax')
    return response


def is_verified(request):
    if request.get_signed_cookie(VERIFIED_COOKIE, default=None, salt=VERIFIED_SALT, max_age=VERIFIED_AGE):
        return True
    # who passed the check before December 2026: then it was kept in the session
    return request.session.get('filter_verified', False)


class FilterCaptchaGateMiddleware(object):
    """
    Protects expensive /filter/ and /questions/ GET pages.

    Rules:
    - page 1 with default sorting is allowed anonymously
    - page > 1 requires prior verification
    - any sorting (o=...) requires prior verification
    - invalid page values are challenged early
    """

    # Both list views run an annotated, paginated ORDER BY that cannot be cached
    guarded_prefixes = ('/filter/', '/questions/')

    def __init__(self, get_response=None):
        self.get_response = get_response

    def __call__(self, request):

        # Only apply to the expensive listing endpoints
        if request.path.startswith(self.guarded_prefixes):

            page = request.GET.get('page') or '1'
            ordering = request.GET.get('o', None)

            try:
                page_num = int(page)
            except (TypeError, ValueError):
                # a non-numeric page is never a real visitor, challenge it
                page_num = 2

            # Challenge if:
            # - deeper page, OR
            # - any sorting is used
            needs_verification = (page_num > 1) or bool(ordering)
            if needs_verification and not is_verified(request):
                context = {
                    'next_url': request.get_full_path(),
                    'site_key': settings.RECAPTCHA_V3_SITE_KEY
                }
                return render(request, 'website/templates/filter_verify.html', context)

        return self.get_response(request)
