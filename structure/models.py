import uuid
from django.db import models


class Faculty(models.Model):
    id         = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name       = models.CharField(max_length=255, unique=True, verbose_name="Название")
    short_name = models.CharField(max_length=50, verbose_name="Краткое название")

    class Meta:
        verbose_name        = "Факультет/Институт"
        verbose_name_plural = "Факультеты/Институты"
        ordering            = ['name']

    def __str__(self):
        return self.name


class Department(models.Model):
    id      = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    faculty = models.ForeignKey(
        Faculty,
        related_name='departments',
        on_delete=models.CASCADE,
        verbose_name="Факультет",
    )
    name    = models.CharField(max_length=255, verbose_name="Название кафедры")

    class Meta:
        verbose_name        = "Кафедра"
        verbose_name_plural = "Кафедры"
        ordering            = ['name']
        # FIX #9: запрещаем две кафедры с одинаковым именем в одном факультете.
        # Без этого ограничения можно создать дубли, которые ломают фильтрацию
        # пользователей и аналитику по кафедрам.
        unique_together = [('faculty', 'name')]

    def __str__(self):
        return f"{self.name} ({self.faculty.short_name})"
