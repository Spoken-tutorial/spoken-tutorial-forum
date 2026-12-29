import os

from django.conf import settings
from django.http import HttpResponseRedirect, HttpResponse
from django.contrib.auth import login, logout
from django.shortcuts import render
from django.template.context_processors import csrf

from forums.forms import UserLoginForm
from forums.redirects import safe_next_url
from forums.sso import (
    SOCIAL_RETURN_SESSION_KEY,
    SOCIAL_SSO_VERIFIED_SESSION_KEY,
    SocialSSOError,
    clean_next_url,
    get_or_create_social_user,
    verify_social_sso_token,
)


def user_login(request):
    if request.user.is_anonymous:
        if request.method == 'POST':
            form = UserLoginForm(request.POST)
            if form.is_valid():
                cleaned_data = form.cleaned_data
                user = cleaned_data.get("user")
                login(request, user)
                return HttpResponseRedirect(safe_next_url(request, request.POST.get('next')))
        else:
            form = UserLoginForm()

        next_url = request.GET.get('next')
        resetpasssucs = request.GET.get('resetpass', False)
        context = {
            'form': form,
            'next': next_url,
            'resetpasssucs': resetpasssucs
        }
        context.update(csrf(request))
        return render(request, 'forums/templates/user-login.html', context)
    else:
        return HttpResponseRedirect('/')


def user_logout(request):
    logout(request)
    return HttpResponseRedirect('/')


def updatepassword(request):
    """The accounts belong to the main site, passwords are changed there."""
    return HttpResponseRedirect('https://spoken-tutorial.org/accounts/change-password/')


def robots_txt(request):
    with open(os.path.join(settings.BASE_DIR, 'robots.txt')) as f:
        content = f.read()
    return HttpResponse(content, content_type="text/plain")


def social_sso_login(request):
    """Authenticate a Spoken Social learner via a short-lived signed JWT."""
    token = request.GET.get('token', '')
    next_url = clean_next_url(request.GET.get('next', '/'))

    try:
        claims = verify_social_sso_token(token)
        user, _ = get_or_create_social_user(
            email=claims.get('email', ''),
            name=claims.get('name', ''),
            swayam_sub=claims.get('swayam_sub', ''),
        )
    except SocialSSOError as exc:
        return HttpResponse(exc.message, status=exc.status_code, content_type='text/plain')

    login(request, user, backend='spoken_auth.backends.DrupalAuthBackend')
    request.session[SOCIAL_RETURN_SESSION_KEY] = clean_next_url(claims.get('return_to', '/'))
    request.session[SOCIAL_SSO_VERIFIED_SESSION_KEY] = True
    return HttpResponseRedirect(next_url)
