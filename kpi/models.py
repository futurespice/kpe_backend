import uuid
from django.db import models
from django.conf import settings
from core.models import TimeStampedModel


class KPICategory(models.TextChoices):
    SCIENCE     = 'SCIENCE',     'Научная работа'
    EDUCATIONAL = 'EDUCATIONAL', 'Учебно-методическая работа'
    AFFAIR      = 'AFFAIR',      'Воспитательная работа'


class KPIIndicator(models.Model):
    id          = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name        = models.CharField(max_length=255, verbose_name="Название критерия")
    description = models.TextField(blank=True, verbose_name="Описание")
    max_score   = models.DecimalField(max_digits=5, decimal_places=2, verbose_name="Максимальный балл")
    weight      = models.DecimalField(max_digits=3, decimal_places=2, verbose_name="Вес критерия")
    category    = models.CharField(max_length=20, choices=KPICategory.choices, verbose_name="Категория")
    is_active   = models.BooleanField(default=True, verbose_name="Активен")

    class Meta:
        verbose_name        = "Справочник KPI"
        verbose_name_plural = "Справочники KPI"
        ordering            = ['category', 'name']

    def __str__(self):
        return f"{self.name} ({self.get_category_display()})"


class KPIValueStatus(models.TextChoices):
    SUBMITTED    = 'SUBMITTED',    'На рассмотрении'
    UNDER_REVIEW = 'UNDER_REVIEW', 'Изучается'
    APPROVED     = 'APPROVED',     'Одобрено'
    REJECTED     = 'REJECTED',     'Отклонено'


class KPIValue(TimeStampedModel):
    id        = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user      = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name='kpi_values',
        on_delete=models.PROTECT,
        verbose_name="Преподаватель"
    )
    indicator = models.ForeignKey(
        KPIIndicator,
        related_name='values',
        on_delete=models.PROTECT,
        verbose_name="Критерий"
    )
    submitted_value = models.DecimalField(max_digits=5, decimal_places=2, verbose_name="Запрошенный балл")
    approved_value  = models.DecimalField(
        max_digits=5, decimal_places=2,
        null=True, blank=True,
        verbose_name="Утвержденный балл"
    )
    status = models.CharField(
        max_length=20,
        choices=KPIValueStatus.choices,
        default=KPIValueStatus.SUBMITTED,
        db_index=True,
        verbose_name="Статус"
    )
    evidence_document = models.FileField(
        upload_to='kpi/evidence/',
        blank=True, null=True,
        verbose_name="Подтверждающий документ"
    )
    period_month     = models.IntegerField(verbose_name="Месяц (1-12)")
    period_year      = models.IntegerField(verbose_name="Год", db_index=True)
    reviewer_comment = models.TextField(null=True, blank=True, verbose_name="Комментарий проверяющего")
    reviewed_by      = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name='reviewed_kpi_values',
        null=True, blank=True,
        on_delete=models.SET_NULL,
        verbose_name="Проверяющий"
    )

    class Meta:
        verbose_name        = "Значение KPI"
        verbose_name_plural = "Значения KPI"
        ordering            = ['-period_year', '-period_month', '-created_at']
        # FIX #6: запрещаем повторную подачу одного критерия за один период.
        # Преподаватель не может подать один и тот же KPI дважды за один месяц.
        # На уровне БД — UNIQUE constraint, на уровне API — валидация в сериализаторе.
        unique_together = [('user', 'indicator', 'period_month', 'period_year')]

    def __str__(self):
        return f"{self.user.get_full_name()} — {self.indicator.name} ({self.period_month}/{self.period_year})"
