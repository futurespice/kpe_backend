"""
documents/crypto/key_encryption.py
────────────────────────────────────
Шифрование приватных RSA-ключей перед сохранением в БД.

Решение: Fernet (AES-128-CBC + HMAC-SHA256).
Ключ шифрования SIGNING_KEY_ENCRYPTION_KEY хранится ТОЛЬКО в env.

Генерация ключа:
    python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
"""
import logging

from django.conf import settings

logger = logging.getLogger(__name__)

# CRIT-B FIX: ровно 32 байта → корректный Fernet-ключ (44 символа base64).
# Ранее использовалось 34-байтовое значение → ValueError при первом вызове.
_DEV_KEY = b'dev-unsafe-key-32bytes-padding!!'  # ровно 32 байта
assert len(_DEV_KEY) == 32, "Dev key must be exactly 32 bytes"


def _get_fernet():
    """Возвращает Fernet-экземпляр с ключом из settings."""
    try:
        from cryptography.fernet import Fernet
    except ImportError:
        raise RuntimeError(
            "Пакет 'cryptography' не установлен. "
            "Выполните: pip install cryptography"
        )

    raw_key = getattr(settings, 'SIGNING_KEY_ENCRYPTION_KEY', None)
    if not raw_key:
        if settings.DEBUG:
            # В dev без ключа используем статичный ключ — только для разработки.
            # CRIT-B FIX: используем ровно 32 байта.
            import base64
            raw_key = base64.urlsafe_b64encode(_DEV_KEY).decode()
            logger.warning(
                "SIGNING_KEY_ENCRYPTION_KEY не задан. "
                "Используется dev-ключ — ТОЛЬКО для локальной разработки!"
            )
        else:
            raise RuntimeError(
                "SIGNING_KEY_ENCRYPTION_KEY не задан в переменных окружения. "
                "Приватные ключи не могут храниться безопасно."
            )

    return Fernet(raw_key.encode() if isinstance(raw_key, str) else raw_key)


def encrypt_private_key(private_key_pem: str) -> str:
    """
    Шифрует PEM-строку приватного ключа.
    Возвращает зашифрованную строку (Fernet token, base64url-safe).
    """
    fernet = _get_fernet()
    encrypted = fernet.encrypt(private_key_pem.encode('utf-8'))
    return encrypted.decode('utf-8')


def decrypt_private_key(encrypted_pem: str) -> str:
    """
    Расшифровывает зашифрованный приватный ключ.
    Возвращает оригинальную PEM-строку.
    """
    fernet = _get_fernet()
    decrypted = fernet.decrypt(encrypted_pem.encode('utf-8'))
    return decrypted.decode('utf-8')


def is_encrypted(value: str) -> bool:
    """
    Проверяет, является ли значение зашифрованным Fernet-токеном.

    HIGH-A FIX: старая реализация проверяла startswith('gAAAAA').
    Fernet-токены начинаются с 'gA', но 3-й символ зависит от timestamp
    и менялся по мере роста времени UNIX — в 2025+ токены начинаются с 'gAAAAAB'.
    Проверка 'gAAAAA' давала False для реальных токенов → попытка расшифровать
    незашифрованный PEM → исключение при миграции legacy-данных.

    Надёжный критерий: незашифрованные PEM всегда начинаются с '-----BEGIN'.
    Всё остальное — Fernet-токен.
    """
    return not value.startswith('-----')
