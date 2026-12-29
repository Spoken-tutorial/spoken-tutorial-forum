"""Entry point for the application server (uWSGI, see deploy/uwsgi.ini)."""
import os

os.environ["DJANGO_SETTINGS_MODULE"] = "forums.settings"

from django.core.wsgi import get_wsgi_application  # noqa: E402

application = get_wsgi_application()
