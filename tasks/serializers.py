from rest_framework import serializers
from django.contrib.auth import get_user_model
from django.utils import timezone
from .models import Task, TaskRouting, TaskRoutingStatus

User = get_user_model()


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
        """Количество дочерних делегирований."""
        return obj.child_routes.count()


class TaskCreateSerializer(serializers.Serializer):
    title         = serializers.CharField(max_length=255)
    description   = serializers.CharField()
    deadline      = serializers.DateTimeField()
    attachment    = serializers.FileField(required=False)
    recipient_ids = serializers.ListField(
        child=serializers.UUIDField(), min_length=1, write_only=True,
    )

    def validate_deadline(self, value):
        """
        LOW-A FIX: дедлайн не может быть в прошлом.
        Ранее это поле не валидировалось — можно было создать задачу с
        дедлайном вчера, и Celery немедленно пометил бы её как EXPIRED
        на следующем часовом тике, не давая исполнителю ничего сделать.
        """
        if value <= timezone.now():
            raise serializers.ValidationError(
                "Дедлайн не может быть в прошлом или равен текущему времени."
            )
        return value


class TaskDelegateSerializer(serializers.Serializer):
    recipient_ids = serializers.ListField(
        child=serializers.UUIDField(), min_length=1, write_only=True,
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
    completion_report = serializers.CharField(required=False, allow_blank=True)
    completion_file   = serializers.FileField(required=False)
