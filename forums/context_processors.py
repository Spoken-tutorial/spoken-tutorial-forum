from django.conf import settings


def social_integration(request):
    return {
        'SOCIAL_BASE_URL': getattr(settings, 'SOCIAL_BASE_URL', ''),
    }
