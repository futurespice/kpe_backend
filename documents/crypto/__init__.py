from django.conf import settings

def get_verify_url_base() -> str:
    """Базовый URL страницы верификации на фронтенде."""
    try:
        return getattr(settings, 'DOCUMENT_VERIFY_URL_BASE',
                       'http://localhost:3000/verify/')
    except Exception:
        return 'http://localhost:3000/verify/'
