import uuid
from django.db import models
from django.conf import settings
from django.utils import timezone
from core.models import TimeStampedModel
from functools import cached_property


def get_current_academic_year() -> str:
    now = timezone.now()
    return f"{now.year}/{now.year + 1}" if now.month >= 9 else f"{now.year - 1}/{now.year}"


def document_upload_path(instance, filename: str) -> str:
    return f"documents/{instance.academic_year}/{instance.uploaded_by_id}/{filename}"


def signed_document_upload_path(instance, filename: str) -> str:
    return f"documents/signed/{instance.document.academic_year}/{filename}"


class ApprovalStage(models.TextChoices):
    DIRECTOR       = 'DIRECTOR',       'Директор'
    METHOD_COUNCIL = 'METHOD_COUNCIL', 'Методический совет'
    HEAD_OF_DEPT   = 'HEAD_OF_DEPT',   'Заведующий кафедрой'


APPROVAL_ORDER = [
    ApprovalStage.DIRECTOR,
    ApprovalStage.METHOD_COUNCIL,
    ApprovalStage.HEAD_OF_DEPT,
]

STAGE_ALLOWED_ROLES = {
    ApprovalStage.DIRECTOR:       ['RECTOR', 'VICE_RECTOR', 'ADMIN'],
    ApprovalStage.METHOD_COUNCIL: ['SCIENCE_DEP', 'STUDENT_AFFAIRS', 'ADMIN'],
    ApprovalStage.HEAD_OF_DEPT:   ['HEAD_OF_DEPT', 'ADMIN'],
}


class Document(TimeStampedModel):
    id            = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title         = models.CharField(max_length=255, verbose_name="Название документа")
    file          = models.FileField(upload_to=document_upload_path, verbose_name="Файл документа")
    uploaded_by   = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name='uploaded_documents', verbose_name="Загрузил",
    )
    academic_year = models.CharField(
        max_length=9, default=get_current_academic_year,
        db_index=True, verbose_name="Учебный год",
        help_text="Формат: '2025/2026'",
    )
    description   = models.TextField(blank=True, verbose_name="Описание")
    is_archived   = models.BooleanField(default=False, db_index=True, verbose_name="В архиве")

    class Meta:
        verbose_name        = "Документ"
        verbose_name_plural = "Документы"
        ordering            = ['-created_at']

    def __str__(self):
        return f"{self.title} ({self.academic_year})"

    # ── FIX HIGH-4: N+1 — approvals теперь кэшируются через cached_property ──
    # Все три свойства ниже раньше делали отдельный SELECT каждый раз.
    # Теперь первый вызов выполняет один запрос, последующие используют кэш.
    # При prefetch_related('approvals') в QuerySet кэш заполняется из prefetch.

    @cached_property
    def _approvals_cache(self):
        """Единственный SELECT для approvals. Остальные свойства используют этот кэш."""
        return list(self.approvals.all())

    @property
    def approval_status(self) -> dict:
        result = {
            stage: {'approved': False, 'approved_by': None, 'approved_at': None}
            for stage in APPROVAL_ORDER
        }
        for approval in self._approvals_cache:
            result[approval.stage] = {
                'approved':    True,
                'approved_by': str(approval.approved_by) if approval.approved_by_id else None,
                'approved_at': approval.approved_at,
            }
        return result

    @property
    def is_fully_approved(self) -> bool:
        approved = {a.stage for a in self._approvals_cache}
        return all(s in approved for s in APPROVAL_ORDER)

    @property
    def next_pending_stage(self):
        approved = {a.stage for a in self._approvals_cache}
        for stage in APPROVAL_ORDER:
            if stage not in approved:
                return stage
        return None

    def invalidate_approvals_cache(self):
        """Явная инвалидация кэша после создания нового согласования."""
        if '_approvals_cache' in self.__dict__:
            del self.__dict__['_approvals_cache']


class DocumentApproval(models.Model):
    id          = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document    = models.ForeignKey(Document, on_delete=models.CASCADE, related_name='approvals')
    stage       = models.CharField(max_length=20, choices=ApprovalStage.choices, db_index=True)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='document_approvals',
    )
    approved_at = models.DateTimeField(auto_now_add=True)
    comment     = models.TextField(blank=True)

    class Meta:
        verbose_name        = "Согласование документа"
        verbose_name_plural = "Согласования документов"
        ordering            = ['approved_at']
        unique_together     = [('document', 'stage')]

    def __str__(self):
        return f"{self.document.title} — {self.get_stage_display()} ({self.approved_by})"


class SigningKey(models.Model):
    """
    FIX CRIT-3: Приватный ключ теперь хранится в зашифрованном виде.

    Поле private_key_pem содержит Fernet-зашифрованную строку.
    Для получения реального ключа нужно:
        from documents.crypto.key_encryption import decrypt_private_key
        real_pem = decrypt_private_key(signing_key.private_key_pem)

    Ключ шифрования (SIGNING_KEY_ENCRYPTION_KEY) хранится только в env.
    """
    id              = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user            = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='signing_key', verbose_name="Пользователь",
    )
    # FIX CRIT-3: хранит зашифрованный (Fernet) приватный ключ
    private_key_pem = models.TextField(verbose_name="Приватный ключ (зашифрован Fernet)")
    public_key_pem  = models.TextField(verbose_name="Публичный ключ (PEM)")
    created_at      = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name        = "Ключ подписи"
        verbose_name_plural = "Ключи подписей"

    def __str__(self):
        return f"Ключ: {self.user}"

    def get_private_key_pem(self) -> str:
        """
        FIX CRIT-3: расшифровывает и возвращает реальный приватный ключ.
        Используй этот метод вместо прямого обращения к private_key_pem.
        """
        from documents.crypto.key_encryption import decrypt_private_key, is_encrypted
        if is_encrypted(self.private_key_pem):
            return decrypt_private_key(self.private_key_pem)
        # Миграционный путь: ключ ещё не зашифрован (legacy данные)
        return self.private_key_pem


class DocumentSignature(models.Model):
    id                = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document          = models.ForeignKey(
        Document, on_delete=models.CASCADE,
        related_name='signatures', verbose_name="Документ",
    )
    approval          = models.OneToOneField(
        DocumentApproval, on_delete=models.CASCADE,
        related_name='signature', verbose_name="Согласование",
    )
    signer            = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name='document_signatures', verbose_name="Подписант",
    )
    stage             = models.CharField(
        max_length=20, choices=ApprovalStage.choices,
        db_index=True, verbose_name="Стадия",
    )
    file_hash         = models.CharField(
        max_length=64, verbose_name="SHA-256 хэш файла",
        help_text="Hex-строка SHA-256. Изменение файла инвалидирует подпись.",
    )
    signature_b64     = models.TextField(verbose_name="Цифровая подпись (Base64 RSA-PSS)")
    public_key_pem    = models.TextField(verbose_name="Публичный ключ подписанта (PEM)")
    verification_code = models.UUIDField(
        default=uuid.uuid4, unique=True,
        db_index=True, verbose_name="Код верификации",
    )
    signed_at         = models.DateTimeField(auto_now_add=True, verbose_name="Дата подписания")
    stamped_file      = models.FileField(
        upload_to=signed_document_upload_path,
        null=True, blank=True,
        verbose_name="PDF со штампами",
    )

    class Meta:
        verbose_name        = "Цифровая подпись документа"
        verbose_name_plural = "Цифровые подписи документов"
        ordering            = ['signed_at']
        unique_together     = [('document', 'stage')]

    def __str__(self):
        return (
            f"{self.document.title} | "
            f"{self.get_stage_display()} | "
            f"{self.signer.get_full_name()}"
        )
