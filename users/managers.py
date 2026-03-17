from django.contrib.auth.models import BaseUserManager
from django.db import IntegrityError


class CustomUserManager(BaseUserManager):
    """
    Кастомный менеджер: основной идентификатор — email, не username.
    username генерируется автоматически и гарантированно уникален.
    """

    def _generate_username(self, email: str) -> str:
        """
        Генерирует уникальный username из email.

        FIX HIGH-2: старая реализация имела race condition:
          exists() → создать — два параллельных запроса получали одинаковый
          username → UNIQUE constraint error.

        Новая реализация: всегда добавляет uuid-суффикс без предварительной
        проверки. Вероятность коллизии uuid4[:8] ≈ 1/4 млрд — практически нулевая.
        """
        import uuid
        base = email.split('@')[0][:22]  # max 22 символа, ещё 8 на суффикс = 30
        return f"{base}_{uuid.uuid4().hex[:8]}"

    def create_user(self, email: str, password=None, **extra_fields):
        if not email:
            raise ValueError('Email обязателен.')
        email = self.normalize_email(email)

        # FIX HIGH-2: генерируем username с uuid-суффиксом,
        # не делаем предварительный SELECT — нет race condition.
        extra_fields.setdefault('username', self._generate_username(email))

        user = self.model(email=email, **extra_fields)
        user.set_password(password)

        # Ещё одна защита: если всё-таки коллизия (крайне маловероятно) —
        # повторяем с новым суффиксом.
        for attempt in range(3):
            try:
                user.save(using=self._db)
                return user
            except IntegrityError as exc:
                if 'username' in str(exc).lower() and attempt < 2:
                    user.username = self._generate_username(email)
                else:
                    raise

        return user  # никогда не достигается, но для type checker

    def create_superuser(self, email: str, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('role', 'ADMIN')

        if not extra_fields.get('is_staff'):
            raise ValueError('Superuser должен иметь is_staff=True.')
        if not extra_fields.get('is_superuser'):
            raise ValueError('Superuser должен иметь is_superuser=True.')

        return self.create_user(email, password, **extra_fields)
