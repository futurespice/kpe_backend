"""
documents/crypto/signing.py
───────────────────────────
RSA-2048 + SHA-256 цифровая подпись документов.

Схема:
  1. Вычисляем SHA-256 хэш файла (compute_file_hash → hex string).
  2. Подписываем хэш приватным ключом RSA-PSS (sign_document).
     Используем hashes.Prehashed, чтобы библиотека не хешировала данные повторно.
  3. При верификации пересчитываем хэш текущего файла и сравниваем
     с подписью через публичный ключ (verify_document_signature).

Совместимость: cryptography >= 38.0.0 (проверено на 42.x).
"""

import hashlib
import base64
import logging

logger = logging.getLogger(__name__)

try:
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa, padding
    from cryptography.hazmat.backends import default_backend
    from cryptography.exceptions import InvalidSignature
    CRYPTO_AVAILABLE = True
except ImportError:
    CRYPTO_AVAILABLE = False
    logger.warning('cryptography не установлена — цифровая подпись недоступна. '
                   'Установите: pip install cryptography')


# ──────────────────────────────────────────────────────────────────────────────
#  Генерация ключевой пары RSA-2048
# ──────────────────────────────────────────────────────────────────────────────

def generate_key_pair() -> tuple[str, str]:
    """
    Генерирует RSA-2048 ключевую пару.

    Returns:
        (private_key_pem: str, public_key_pem: str)

    Raises:
        RuntimeError: если cryptography не установлена.
    """
    if not CRYPTO_AVAILABLE:
        raise RuntimeError('Пакет cryptography не установлен.')

    private_key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048,
        backend=default_backend(),
    )
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode('utf-8')

    public_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode('utf-8')

    return private_pem, public_pem


# ──────────────────────────────────────────────────────────────────────────────
#  Хэш файла
# ──────────────────────────────────────────────────────────────────────────────

def compute_file_hash(file_content: bytes) -> str:
    """
    Вычисляет SHA-256 хэш байтов файла.

    Returns:
        hex-строка хэша, ровно 64 символа (32 байта).
    """
    return hashlib.sha256(file_content).hexdigest()


# ──────────────────────────────────────────────────────────────────────────────
#  Подпись документа
# ──────────────────────────────────────────────────────────────────────────────

def sign_document(file_hash_hex: str, private_key_pem: str) -> str:
    """
    Подписывает SHA-256 хэш документа приватным ключом RSA-PSS.

    Используем hashes.Prehashed(hashes.SHA256()), чтобы явно указать:
    «данные уже захэшированы — не применяй SHA-256 повторно».
    Без Prehashed получилось бы SHA-256(SHA-256(file)), что некорректно.

    Args:
        file_hash_hex:   Hex-строка SHA-256 хэша (64 символа / 32 байта).
        private_key_pem: PEM-строка приватного ключа PKCS8.

    Returns:
        Base64-строка RSA-PSS подписи.

    Raises:
        RuntimeError: если cryptography не установлена.
        ValueError:   если file_hash_hex имеет неверную длину.
    """
    if not CRYPTO_AVAILABLE:
        raise RuntimeError('Пакет cryptography не установлен.')

    if len(file_hash_hex) != 64:
        raise ValueError(
            f'file_hash_hex должен быть 64 символа (SHA-256), '
            f'получено {len(file_hash_hex)}.'
        )

    private_key = serialization.load_pem_private_key(
        private_key_pem.encode('utf-8'),
        password=None,
        backend=default_backend(),
    )

    hash_bytes = bytes.fromhex(file_hash_hex)   # строго 32 байта

    signature = private_key.sign(
        hash_bytes,
        padding.PSS(
            mgf=padding.MGF1(hashes.SHA256()),
            salt_length=padding.PSS.MAX_LENGTH,
        ),
        hashes.Prehashed(hashes.SHA256()),
    )
    return base64.b64encode(signature).decode('utf-8')


# ──────────────────────────────────────────────────────────────────────────────
#  Верификация подписи
# ──────────────────────────────────────────────────────────────────────────────

def verify_document_signature(
    file_hash_hex: str,
    signature_b64: str,
    public_key_pem: str,
) -> bool:
    """
    Проверяет RSA-PSS подпись документа.

    Алгоритм:
      1. Декодируем Base64-подпись и hex-хэш.
      2. Загружаем публичный ключ.
      3. Вызываем public_key.verify() — бросает InvalidSignature если невалидна.

    Args:
        file_hash_hex:  Текущий SHA-256 хэш файла (пересчитанный в момент проверки).
        signature_b64:  Base64 подписи из БД.
        public_key_pem: PEM публичного ключа из БД.

    Returns:
        True  — подпись валидна, файл не изменён с момента подписания.
        False — подпись невалидна или файл изменён.
    """
    if not CRYPTO_AVAILABLE:
        logger.error('cryptography не установлена — верификация невозможна.')
        return False

    try:
        public_key = serialization.load_pem_public_key(
            public_key_pem.encode('utf-8'),
            backend=default_backend(),
        )
        signature  = base64.b64decode(signature_b64)
        hash_bytes = bytes.fromhex(file_hash_hex)

        # salt_length=PSS.AUTO — автоматически определяет длину соли из подписи.
        # Это безопаснее чем MAX_LENGTH при верификации: принимает любую
        # корректную соль, включая MAX_LENGTH использованную при подписании.
        public_key.verify(
            signature,
            hash_bytes,
            padding.PSS(
                mgf=padding.MGF1(hashes.SHA256()),
                salt_length=padding.PSS.AUTO,
            ),
            hashes.Prehashed(hashes.SHA256()),
        )
        return True

    except InvalidSignature:
        logger.warning('Верификация провалена: подпись недействительна.')
        return False
    except Exception as exc:
        logger.error('Ошибка верификации подписи: %s', exc, exc_info=True)
        return False
