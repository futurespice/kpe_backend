import uuid
from django.db import models
from django.conf import settings
from django.contrib.auth.models import AbstractUser
from .managers import CustomUserManager


class Role(models.TextChoices):
    ADMIN           = 'ADMIN',           'Системный администратор'
    RECTOR          = 'RECTOR',          'Ректор'
    VICE_RECTOR     = 'VICE_RECTOR',     'Проректор'
    SCIENCE_DEP     = 'SCIENCE_DEP',     'Научная часть'
    STUDENT_AFFAIRS = 'STUDENT_AFFAIRS', 'Воспитательная часть'
    DEAN            = 'DEAN',            'Декан'
    HEAD_OF_DEPT    = 'HEAD_OF_DEPT',    'Заведующий кафедрой'
    TEACHER         = 'TEACHER',         'Преподаватель'


class User(AbstractUser):
    objects = CustomUserManager()

    id           = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email        = models.EmailField(unique=True, db_index=True)
    role         = models.CharField(max_length=20, choices=Role.choices, default=Role.TEACHER)

    first_name   = models.CharField(max_length=100, verbose_name="Имя")
    last_name    = models.CharField(max_length=100, verbose_name="Фамилия")
    patronymic   = models.CharField(max_length=100, blank=True, verbose_name="Отчество")
    phone_number = models.CharField(max_length=20, null=True, blank=True, verbose_name="Номер телефона")

    faculty = models.ForeignKey(
        'structure.Faculty',
        on_delete=models.SET_NULL,
        null=True, blank=True,
        # related_name='users' — вместо дефолтного 'user_set'.
        # Позволяет писать faculty.users.all() вместо faculty.user_set.all().
        related_name='users',
        verbose_name="Факультет",
    )
    department = models.ForeignKey(
        'structure.Department',
        on_delete=models.SET_NULL,
        null=True, blank=True,
        # related_name='users' — аналогично для кафедры.
        related_name='users',
        verbose_name="Кафедра",
    )

    USERNAME_FIELD  = 'email'
    REQUIRED_FIELDS = ['username', 'first_name', 'last_name']

    class Meta:
        verbose_name        = "Пользователь"
        verbose_name_plural = "Пользователи"
        ordering            = ['last_name', 'first_name']

    def __str__(self):
        return f"{self.last_name} {self.first_name} ({self.get_role_display()})"
