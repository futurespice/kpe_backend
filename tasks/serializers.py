from rest_framework import serializers
from django.contrib.auth import get_user_model
from django.utils import timezone
from .models import Task, TaskRouting, TaskRoutingStatus

User = get_user_model()

# Разрешённые MIME-типы для вложений к задачам
_TASK_ALLOWED_CONTENT_TYPES = {
    'application/pdf',
    'image/jpeg',
    'image/png',
    'image/gif',
    'application/msword',
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    'application/vnd.ms-excel',
    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    'application/zip',
    'text/plain',
}
_TASK_MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 МБ

# MED-1: максимальное число получателей задачи за один запрос.
# Без ограничения можно прислать 5000 UUID → bulk_create 5000 строк → DoS.
_RECIPIENT_IDS_MAX = 50

# LOW-6: лимит текстовых полей.
# TextField без max_length принимает строки любой длины (сотни МБ),
# что перегружает сеть, Gunicorn-воркер и БД.
_TEXT_MAX_LENGTH = 10_000


def _validate_task_file(value):
    """
    Валидация MIME-типа и размера для файлов задач.
    Используется и для attachment (создание), и для completion_file (отчёт).
    """
    if value is None:
        return value
    if value.content_type not in _TASK_ALLOWED_CONTENT_TYPES:
        raise serializers.ValidationError(
            "Разрешены только: PDF, JPEG, PNG, GIF, DOC, DOCX, XLS, XLSX, ZIP, TXT."
        )
    if value.size > _TASK_MAX_FILE_SIZE:
        raise serializers.ValidationError(
            "Размер файла не должен превышать 10 МБ."
        )
    return value


class TaskSerializer(serializers.ModelSerializer):
    creator_name = serializers.CharField(source='creator.get_full_name', read_only=True)

    class Meta:
        model  = Task
        fields = (
            'id', 'title', 'description', 'creator', 'creator_name',
            'deadline', 'attachment', 'is_global', 'created_at', 'updated_at',
        )
        read_only_fields = ('id', 'creator', 'is_global', 'created_at', 'updated_at')


class TaskRoutingSerializer(serializers.ModelSerializer):
    task           = TaskSerializer(read_only=True)
    sender_name    = serializers.CharField(source='sender.get_full_name',    read_only=True)
    recipient_name = serializers.CharField(source='recipient.get_full_name', read_only=True)
    child_count    = serializers.SerializerMethodField()

    class Meta:
        model  = TaskRouting
        fields = (
            'id', 'task',
            'sender', 'sender_name',
            'recipient', 'recipient_name',
            'parent_route', 'status',
            'completion_report', 'completion_file',
            'assigned_at', 'completed_at',
            'child_count',
        )
        read_only_fields = (
            'id', 'task', 'sender', 'recipient',
            'parent_route', 'assigned_at', 'completed_at',
        )

    def get_child_count(self, obj) -> int:
        # HIGH-1 FIX: .count() обходит prefetch-кэш Django и всегда делал отдельный
        # SELECT COUNT(*) на каждый объект в списке (N+1).
        # len(.all()) использует уже загруженный prefetch_related('child_routes')
        # и не делает дополнительных запросов.
        return len(obj.child_routes.all())


class TaskCreateSerializer(serializers.Serializer):
    title         = serializers.CharField(max_length=255)
    # LOW-6 FIX: max_length защищает от вставки сотен МБ текста
    description   = serializers.CharField(max_length=_TEXT_MAX_LENGTH)
    deadline      = serializers.DateTimeField()
    attachment    = serializers.FileField(required=False)
    # MED-1 FIX: max_length=50 — предотвращает bulk_create 5000+ строк за раз
    recipient_ids = serializers.ListField(
        child=serializers.UUIDField(),
        min_length=1,
        max_length=_RECIPIENT_IDS_MAX,
        write_only=True,
    )

    def validate_attachment(self, value):
        return _validate_task_file(value)

    def validate_deadline(self, value):
        if value <= timezone.now():
            raise serializers.ValidationError(
                "Дедлайн не может быть в прошлом или равен текущему времени."
            )
        return value

    def validate(self, data):
        # LOW-5 FIX: запрет самоназначения — пользователь не может назначить задачу сам себе.
        # Приводит к тому, что одна задача оказывается одновременно в inbox и outbox,
        # что ломает UX и логику отчётности.
        request = self.context.get('request')
        if request:
            user_id = request.user.id
            if user_id in data.get('recipient_ids', []):
                raise serializers.ValidationError(
                    {"recipient_ids": "Нельзя назначить задачу самому себе."}
                )
        return data


class TaskDelegateSerializer(serializers.Serializer):
    # MED-1 FIX: ограничение и здесь — делегировать 1000 людям одновременно нельзя
    recipient_ids = serializers.ListField(
        child=serializers.UUIDField(),
        min_length=1,
        max_length=_RECIPIENT_IDS_MAX,
        write_only=True,
    )
    comment = serializers.CharField(required=False, allow_blank=True)


class TaskStatusUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(
        choices=[
            TaskRoutingStatus.IN_PROGRESS,
            TaskRoutingStatus.COMPLETED,
            TaskRoutingStatus.REJECTED,
        ]
    )
    # LOW-6 FIX: ограничение длины отчёта
    completion_report = serializers.CharField(
        required=False, allow_blank=True, max_length=_TEXT_MAX_LENGTH,
    )
    completion_file = serializers.FileField(required=False)

    def validate_completion_file(self, value):
        return _validate_task_file(value)
