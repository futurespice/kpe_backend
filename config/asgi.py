"""
ASGI config for kpe_backend project.
"""
import os

from django.core.asgi import get_asgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

try:
    from dotenv import load_dotenv
    load_dotenv(override=False)
except ImportError:
    pass

application = get_asgi_application()
