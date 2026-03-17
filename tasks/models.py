import uuid
from django.db import models
from django.conf import settings
from core.models import TimeStampedModel


class Task(TimeStampedModel):
    id          = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title       = models.CharField(max_length=255, verbose_name="Заголовок")
    description = models.TextField(verbose_name="Описание")
    creator     = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name='created_tasks',
        on_delete=models.PROTECT,
        verbose_name="Создатель"
    )
    deadline    = models.DateTimeField(verbose_name="Дедлайн")
    attachment  = models.FileField(
        upload_to='tasks/attachments/',
        null=True, blank=True,
        verbose_name="Вложение"
    )
    is_global   = models.BooleanField(default=False, verbose_name="Глобальная задача")

    class Meta:
        verbose_name        = "Задача"
        verbose_name_plural = "Задачи"
        ordering            = ['-created_at']

    def __str__(self):
        return self.title


class TaskRoutingStatus(models.TextChoices):
    PENDING     = 'PENDING',     'В ожидании'
    IN_PROGRESS = 'IN_PROGRESS', 'В работе'
    COMPLETED   = 'COMPLETED',   'Выполнено'
    REJECTED    = 'REJECTED',    'Отклонено'
    EXPIRED     = 'EXPIRED',     'Просрочено'


class TaskRouting(models.Model):
    id           = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    task         = models.ForeignKey(
        Task,
        related_name='routes',
        on_delete=models.CASCADE,
        verbose_name="Задача"
    )
    sender       = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name='sent_routes',
        on_delete=models.PROTECT,
        verbose_name="Отправитель"
    )
    recipient    = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name='received_routes',
        on_delete=models.PROTECT,
        db_index=True,
        verbose_name="Получатель (Исполнитель)"
    )
    parent_route = models.ForeignKey(
        'self',
        null=True, blank=True,
        on_delete=models.CASCADE,
        related_name='child_routes',
        verbose_name="Родительский маршрут"
    )
    status           = models.CharField(
        max_length=20,
        choices=TaskRoutingStatus.choices,
        default=TaskRoutingStatus.PENDING,
        db_index=True,
        verbose_name="Статус"
    )
    completion_report = models.TextField(null=True, blank=True, verbose_name="Отчет о выполнении")
    completion_file   = models.FileField(
        upload_to='tasks/completions/',
        null=True, blank=True,
        verbose_name="Файл отчета"
    )
    assigned_at  = models.DateTimeField(auto_now_add=True, verbose_name="Дата назначения")
    completed_at = models.DateTimeField(null=True, blank=True, verbose_name="Дата выполнения")

    class Meta:
        verbose_name        = "Маршрут задачи"
        verbose_name_plural = "Маршруты задач"
        ordering            = ['-assigned_at']
        indexes             = [
            # Имена ≤ 30 символов (ограничение Django/SQLite)
            models.Index(fields=['recipient', 'status'], name='tr_recipient_status_idx'),
            models.Index(fields=['sender',    'status'], name='tr_sender_status_idx'),
        ]

    def __str__(self):
        return f"{self.task.title} → {self.recipient.get_full_name()} ({self.get_status_display()})"
