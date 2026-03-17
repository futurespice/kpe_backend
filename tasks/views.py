from rest_framework import viewsets, status, mixins, filters
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from django_filters.rest_framework import DjangoFilterBackend
from django.db import transaction, models
from django.utils import timezone
from .models import Task, TaskRouting, TaskRoutingStatus
from .serializers import (
    TaskRoutingSerializer, TaskCreateSerializer,
    TaskDelegateSerializer, TaskStatusUpdateSerializer,
)
from django.contrib.auth import get_user_model

User = get_user_model()

DELEGATION_RULES = {
    'ADMIN':           ['RECTOR', 'VICE_RECTOR', 'DEAN', 'HEAD_OF_DEPT', 'TEACHER',
                        'SCIENCE_DEP', 'STUDENT_AFFAIRS'],
    'RECTOR':          ['VICE_RECTOR', 'DEAN', 'SCIENCE_DEP', 'STUDENT_AFFAIRS'],
    'VICE_RECTOR':     ['DEAN', 'SCIENCE_DEP', 'STUDENT_AFFAIRS'],
    'SCIENCE_DEP':     ['DEAN'],
    'STUDENT_AFFAIRS': ['DEAN'],
    'DEAN':            ['HEAD_OF_DEPT'],
    'HEAD_OF_DEPT':    ['TEACHER'],
}

# Финальные статусы — из них нельзя делегировать или менять статус
FINAL_STATUSES = {
    TaskRoutingStatus.COMPLETED,
    TaskRoutingStatus.REJECTED,
    TaskRoutingStatus.EXPIRED,
}


class TaskRoutingViewSet(viewsets.GenericViewSet, mixins.RetrieveModelMixin):
    queryset = TaskRouting.objects.all().select_related(
        'task', 'task__creator',
        'sender', 'sender__faculty', 'sender__department',
        'recipient', 'recipient__faculty', 'recipient__department',
    ).prefetch_related('child_routes')
    serializer_class   = TaskRoutingSerializer
    permission_classes = [IsAuthenticated]
    parser_classes     = [MultiPartParser, FormParser, JSONParser]
    filter_backends    = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields   = ['status']
    ordering_fields    = ['assigned_at', 'completed_at']
    ordering           = ['-assigned_at']

    def get_queryset(self):
        user = self.request.user
        return self.queryset.filter(
            models.Q(sender=user) |
            models.Q(recipient=user) |
            models.Q(task__creator=user)
        ).distinct()

    def create(self, request, *args, **kwargs):
        serializer = TaskCreateSerializer(
            data=request.data, context={'request': request}
        )
        serializer.is_valid(raise_exception=True)

        data          = serializer.validated_data
        recipient_ids = data['recipient_ids']

        recipients = list(
            User.objects.filter(id__in=recipient_ids).select_related(
                'department', 'department__faculty', 'faculty',
            )
        )

        if not recipients:
            return Response(
                {"detail": "Получатели не найдены."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if request.user.role != 'ADMIN':
            allowed_roles = DELEGATION_RULES.get(request.user.role, [])
            invalid = [u for u in recipients if u.role not in allowed_roles]
            if invalid:
                names = ', '.join(str(u) for u in invalid)
                return Response(
                    {"detail": (
                        f"{request.user.get_role_display()} может назначать только: "
                        f"{', '.join(allowed_roles)}. Нарушение иерархии: {names}."
                    )},
                    status=status.HTTP_403_FORBIDDEN,
                )

        with transaction.atomic():
            task = Task.objects.create(
                title       = data['title'],
                description = data['description'],
                deadline    = data['deadline'],
                attachment  = data.get('attachment'),
                creator     = request.user,
            )
            TaskRouting.objects.bulk_create([
                TaskRouting(
                    task      = task,
                    sender    = request.user,
                    recipient = recipient,
                    status    = TaskRoutingStatus.PENDING,
                )
                for recipient in recipients
            ])

        return Response(
            {"detail": "Задача успешно создана.", "task_id": str(task.id)},
            status=status.HTTP_201_CREATED,
        )

    @action(detail=False, methods=['get'])
    def inbox(self, request):
        qs = self.get_queryset().filter(recipient=request.user)
        page = self.paginate_queryset(qs)
        if page is not None:
            return self.get_paginated_response(self.get_serializer(page, many=True).data)
        return Response(self.get_serializer(qs, many=True).data)

    @action(detail=False, methods=['get'])
    def outbox(self, request):
        qs = self.get_queryset().filter(
            models.Q(sender=request.user) | models.Q(task__creator=request.user)
        ).distinct()
        page = self.paginate_queryset(qs)
        if page is not None:
            return self.get_paginated_response(self.get_serializer(page, many=True).data)
        return Response(self.get_serializer(qs, many=True).data)

    @action(detail=True, methods=['post'])
    def delegate(self, request, pk=None):
        parent_route = self.get_object()

        if parent_route.recipient != request.user:
            return Response(
                {"detail": "Вы не можете делегировать чужую задачу."},
                status=status.HTTP_403_FORBIDDEN,
            )

        if parent_route.status in FINAL_STATUSES:
            return Response(
                {"detail": (
                    f"Нельзя делегировать задачу со статусом "
                    f"«{parent_route.get_status_display()}»."
                )},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = TaskDelegateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        recipient_ids = serializer.validated_data['recipient_ids']

        recipients = list(
            User.objects.filter(id__in=recipient_ids).select_related(
                'department', 'department__faculty', 'faculty'
            )
        )

        if not recipients:
            return Response({"detail": "Получатели не найдены."}, status=status.HTTP_400_BAD_REQUEST)

        if request.user.role != 'ADMIN':
            allowed_roles = DELEGATION_RULES.get(request.user.role, [])
            for recipient in recipients:
                if recipient.role not in allowed_roles:
                    return Response(
                        {"detail": (
                            f"{request.user.get_role_display()} может делегировать только: "
                            f"{', '.join(allowed_roles)}. "
                            f"{recipient} — {recipient.get_role_display()}."
                        )},
                        status=status.HTTP_403_FORBIDDEN,
                    )

                if request.user.role == 'DEAN':
                    rf = recipient.department.faculty if recipient.department else recipient.faculty
                    if not rf or rf != request.user.faculty:
                        return Response(
                            {"detail": "Декан может делегировать только на кафедры своего факультета."},
                            status=status.HTTP_403_FORBIDDEN,
                        )

                if request.user.role == 'HEAD_OF_DEPT':
                    if not recipient.department or recipient.department != request.user.department:
                        return Response(
                            {"detail": "Заведующий может делегировать только преподавателям своей кафедры."},
                            status=status.HTTP_403_FORBIDDEN,
                        )

        # MED-2 FIX: проверяем дубли до bulk_create.
        # Без проверки повторный вызов delegate() с теми же recipient_ids
        # создавал дублирующиеся TaskRouting — пользователь видел задачу дважды в inbox.
        recipient_id_set = {r.id for r in recipients}
        already_assigned = set(
            TaskRouting.objects.filter(
                task=parent_route.task,
                recipient__in=recipient_id_set,
            ).values_list('recipient_id', flat=True)
        )
        if already_assigned:
            names = ', '.join(
                str(r) for r in recipients if r.id in already_assigned
            )
            return Response(
                {"detail": f"Задача уже назначена следующим получателям: {names}."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            TaskRouting.objects.bulk_create([
                TaskRouting(
                    task         = parent_route.task,
                    sender       = request.user,
                    recipient    = recipient,
                    parent_route = parent_route,
                    status       = TaskRoutingStatus.PENDING,
                )
                for recipient in recipients
            ])
            if parent_route.status == TaskRoutingStatus.PENDING:
                parent_route.status = TaskRoutingStatus.IN_PROGRESS
                parent_route.save(update_fields=['status'])

        return Response({"detail": "Задача успешно делегирована."}, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['patch'], url_path='status')
    def update_status(self, request, pk=None):
        # HIGH-2 FIX: обёртываем в atomic + select_for_update.
        # Без блокировки два параллельных запроса (двойной клик или медленная сеть)
        # оба проходят проверку FINAL_STATUSES и оба делают save() —
        # задача, уже отмеченная COMPLETED, возвращалась в IN_PROGRESS.
        # select_for_update() сериализует параллельные запросы на уровне БД.
        with transaction.atomic():
            try:
                route = TaskRouting.objects.select_for_update().get(pk=pk)
            except TaskRouting.DoesNotExist:
                return Response(
                    {"detail": "Маршрут задачи не найден."},
                    status=status.HTTP_404_NOT_FOUND,
                )

            if route.recipient != request.user:
                return Response(
                    {"detail": "Вы можете менять статус только своих задач."},
                    status=status.HTTP_403_FORBIDDEN,
                )

            if route.status in FINAL_STATUSES:
                return Response(
                    {"detail": "Статус уже финальный и не может быть изменён."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            serializer = TaskStatusUpdateSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)

            new_status = serializer.validated_data['status']
            route.status = new_status
            route.completed_at = (
                timezone.now()
                if new_status in FINAL_STATUSES
                else None
            )

            if 'completion_report' in serializer.validated_data:
                route.completion_report = serializer.validated_data['completion_report']
            if 'completion_file' in serializer.validated_data:
                route.completion_file = serializer.validated_data['completion_file']

            route.save()

        return Response({"detail": f"Статус изменён на «{route.get_status_display()}»."})
