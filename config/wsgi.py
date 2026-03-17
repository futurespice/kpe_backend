"""
WSGI config for kpe_backend project.
"""
import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

try:
    from dotenv import load_dotenv
    load_dotenv(override=False)
except ImportError:
    pass

application = get_wsgi_application()
