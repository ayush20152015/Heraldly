import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "heraldly.settings")
application = get_wsgi_application()

from calls.checks import require_valid_configuration  # noqa: E402

require_valid_configuration()
