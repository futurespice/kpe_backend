from rest_framework import viewsets, permissions, status, mixins, filters
from rest_framework.decorators import action, api_view, permission_classes as perm_classes
from rest_framework.response import Response
from rest_framework.exceptions import PermissionDenied
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes
from django.db.models import Sum, Count, F, DecimalField, Q
from django.db.models.functions import Coalesce
from django.core.cache import cache
from django_filters.rest_framework import DjangoFilterBackend
from django.contrib.auth import get_user_model

from .models import KPIIndicator, KPIValue, KPIValueStatus, KPICategory
from .serializers import KPIIndicatorSerializer, KPIValueSerializer, KPIValueApproveSerializer

User = get_user_model()

ANALYTICS_CACHE_TTL = 60 * 30  # 30 минут

# LOW-2: допустимый диапазон года для параметров аналитики
_YEAR_MIN = 2000
_YEAR_MAX = 2100


# ──────────────────────────────────────────────────────────────────────────────
#  KPIIndicator ViewSet
# ──────────────────────────────────────────────────────────────────────────────

class KPIIndicatorViewSet(viewsets.ModelViewSet):
    queryset           = KPIIndicator.objects.all()
    serializer_class   = KPIIndicatorSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends    = [DjangoFilterBackend, filters.SearchFilter]
    filterset_fields   = ['category', 'is_active']
    search_fields      = ['name']

    def get_queryset(self):
        qs = super().get_queryset()
        if self.request.user.role != 'ADMIN':
            qs = qs.filter(is_active=True)
        return qs

    def _require_admin(self):
        if self.request.user.role != 'ADMIN':
            raise PermissionDenied("Только администратор может изменять справочник критериев.")

    def perform_create(self, serializer):
        self._require_admin()
        serializer.save()

    def perform_update(self, serializer):
        self._require_admin()
        serializer.save()

    def perform_destroy(self, instance):
        self._require_admin()
        instance.delete()


# ──────────────────────────────────────────────────────────────────────────────
#  KPIValue ViewSet
# ──────────────────────────────────────────────────────────────────────────────

class KPIValueViewSet(
    viewsets.GenericViewSet,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
):
    queryset = KPIValue.objects.select_related(
        'indicator', 'user', 'user__department', 'user__faculty', 'reviewed_by',
    ).all()
    serializer_class   = KPIValueSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends    = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields   = ['status', 'period_year', 'period_month', 'indicator']
    ordering_fields    = ['created_at', 'period_year', 'period_month']
    ordering           = ['-period_year', '-period_month', '-created_at']

    def get_queryset(self):
        user = self.request.user
        qs   = super().get_queryset()

        if user.role in {'ADMIN', 'RECTOR', 'VICE_RECTOR', 'SCIENCE_DEP', 'STUDENT_AFFAIRS'}:
            return qs
        if user.role == 'DEAN':
            return qs.filter(user__faculty=user.faculty) if user.faculty else qs.none()
        if user.role == 'HEAD_OF_DEPT':
            return qs.filter(user__department=user.department) if user.department else qs.none()
        return qs.filter(user=user)

    def perform_create(self, serializer):
        # HIGH-3 FIX: перехватываем IntegrityError от unique_together.
        # Без этого два одновременных запроса (двойной клик, медленный интернет)
        # оба проходили validate() → оба делали INSERT → один падал с IntegrityError
        # → Django возвращал 500 вместо понятного 400.
        from django.db import IntegrityError
        from rest_framework import serializers as drf_serializers
        try:
            serializer.save(user=self.request.user, status=KPIValueStatus.SUBMITTED)
        except IntegrityError:
            raise drf_serializers.ValidationError(
                {"non_field_errors": ["Вы уже подавали этот показатель за данный период."]}
            )

    @action(detail=False, methods=['get'])
    def my(self, request):
        qs   = self.get_queryset().filter(user=request.user)
        page = self.paginate_queryset(qs)
        if page is not None:
            return self.get_paginated_response(self.get_serializer(page, many=True).data)
        return Response(self.get_serializer(qs, many=True).data)

    @action(detail=False, methods=['get'])
    def approvals(self, request):
        user = request.user
        qs   = self.get_queryset().filter(
            status__in=[KPIValueStatus.SUBMITTED, KPIValueStatus.UNDER_REVIEW]
        )

        if user.role == 'HEAD_OF_DEPT':
            if not user.department:
                return Response({'count': 0, 'results': []})
            qs = qs.filter(user__department=user.department)
        elif user.role == 'DEAN':
            if not user.faculty:
                return Response({'count': 0, 'results': []})
            qs = qs.filter(user__faculty=user.faculty)
        elif user.role in {'SCIENCE_DEP', 'STUDENT_AFFAIRS', 'ADMIN', 'RECTOR', 'VICE_RECTOR'}:
            pass
        else:
            return Response({"detail": "Нет доступа."}, status=status.HTTP_403_FORBIDDEN)

        page = self.paginate_queryset(qs)
        if page is not None:
            return self.get_paginated_response(self.get_serializer(page, many=True).data)
        return Response(self.get_serializer(qs, many=True).data)

    @action(detail=True, methods=['patch'], url_path='approve')
    def approve(self, request, pk=None):
        kpi_value = self.get_object()
        user      = request.user

        if kpi_value.status in (KPIValueStatus.APPROVED, KPIValueStatus.REJECTED):
            return Response(
                {"detail": (
                    f"Значение KPI уже находится в финальном статусе "
                    f"«{kpi_value.get_status_display()}» и не может быть изменено."
                )},
                status=status.HTTP_400_BAD_REQUEST,
            )

        can_review = False
        if user.role == 'ADMIN':
            can_review = True
        elif user.role == 'HEAD_OF_DEPT':
            can_review = bool(user.department and user.department == kpi_value.user.department)
        elif user.role == 'DEAN':
            can_review = bool(user.faculty and user.faculty == kpi_value.user.faculty)
        elif user.role in {'SCIENCE_DEP', 'STUDENT_AFFAIRS', 'RECTOR', 'VICE_RECTOR'}:
            can_review = True

        if not can_review:
            return Response(
                {"detail": "Нет прав для проверки этого значения."},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = KPIValueApproveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        kpi_value.status           = data['status']
        kpi_value.reviewed_by      = user
        kpi_value.reviewer_comment = data.get('comment', '')

        if data['status'] == KPIValueStatus.APPROVED:
            approved = data['approved_value']
            if approved > kpi_value.indicator.max_score:
                return Response(
                    {"detail": f"Балл ({approved}) не может превышать максимум ({kpi_value.indicator.max_score})."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            kpi_value.approved_value = approved
        else:
            kpi_value.approved_value = None

        kpi_value.save()
        _invalidate_analytics_cache(kpi_value)
        return Response(self.get_serializer(kpi_value).data)


# ──────────────────────────────────────────────────────────────────────────────
#  Инвалидация кэша
# ──────────────────────────────────────────────────────────────────────────────

def _invalidate_analytics_cache(kpi_value: KPIValue) -> None:
    """Инвалидируем только базовые ключи (без фильтров по периоду)."""
    keys = [f"analytics:user:{kpi_value.user_id}:None:None"]

    if kpi_value.user.department_id:
        keys.append(f"analytics:dept:{kpi_value.user.department_id}:None")
    if kpi_value.user.faculty_id:
        keys.append(f"analytics:faculty:{kpi_value.user.faculty_id}:None")
    keys.append("analytics:university:None")

    for key in keys:
        cache.delete(key)


# ──────────────────────────────────────────────────────────────────────────────
#  Утилиты агрегации
# ──────────────────────────────────────────────────────────────────────────────

def _weighted_score():
    return Coalesce(
        Sum(
            F('approved_value') * F('indicator__weight'),
            output_field=DecimalField(max_digits=10, decimal_places=4),
        ),
        0,
        output_field=DecimalField(max_digits=10, decimal_places=4),
    )


def _kpi_aggregate(qs):
    approved = qs.filter(status=KPIValueStatus.APPROVED)
    total    = approved.aggregate(score=_weighted_score())['score']
    by_cat   = {
        cat.label: float(
            approved.filter(indicator__category=cat)
            .aggregate(score=_weighted_score())['score']
        )
        for cat in KPICategory
    }
    return {'total_score': float(total), 'by_category': by_cat}


def _parse_int_param(value, name):
    """Парсит int query-параметр. Возвращает (int|None, error_response|None)."""
    if value is None:
        return None, None
    try:
        return int(value), None
    except (ValueError, TypeError):
        return None, Response(
            {"detail": f"Параметр '{name}' должен быть целым числом."},
            status=400,
        )


def _validate_year(year_val):
    """
    LOW-2 FIX: проверяет, что год находится в допустимом диапазоне.
    Без этой проверки year=0, year=9999, year=-500 принимались без ошибки —
    запрос возвращал total_score: 0, и клиент не мог отличить "нет данных"
    от "неверный параметр".
    Возвращает None если год корректный, либо Response с 400 если нет.
    """
    if year_val is not None and not (_YEAR_MIN <= year_val <= _YEAR_MAX):
        return Response(
            {"detail": f"Параметр 'year' должен быть от {_YEAR_MIN} до {_YEAR_MAX}."},
            status=400,
        )
    return None


# ──────────────────────────────────────────────────────────────────────────────
#  Аналитика — пользователь
# ──────────────────────────────────────────────────────────────────────────────

@extend_schema(
    parameters=[
        OpenApiParameter('month', OpenApiTypes.INT, description='Месяц (1-12)', required=False),
        OpenApiParameter('year',  OpenApiTypes.INT, description='Год',          required=False),
    ],
    responses={200: OpenApiTypes.OBJECT},
    summary='KPI пользователя — итог за период',
)
@api_view(['GET'])
@perm_classes([permissions.IsAuthenticated])
def analytics_user(request, user_id):
    try:
        target = User.objects.select_related('department', 'faculty').get(id=user_id)
    except User.DoesNotExist:
        return Response({"detail": "Пользователь не найден."}, status=404)

    if request.user.role == 'TEACHER' and request.user != target:
        return Response({"detail": "Нет доступа."}, status=403)
    if request.user.role == 'HEAD_OF_DEPT' and request.user.department != target.department:
        return Response({"detail": "Нет доступа."}, status=403)
    if request.user.role == 'DEAN' and request.user.faculty != target.faculty:
        return Response({"detail": "Нет доступа."}, status=403)

    month_val, err = _parse_int_param(request.query_params.get('month'), 'month')
    if err:
        return err
    year_val, err = _parse_int_param(request.query_params.get('year'), 'year')
    if err:
        return err

    if month_val is not None and not (1 <= month_val <= 12):
        return Response(
            {"detail": "Параметр 'month' должен быть от 1 до 12."},
            status=400,
        )

    # LOW-2 FIX: проверка диапазона года
    err = _validate_year(year_val)
    if err:
        return err

    use_cache = (month_val is None and year_val is None)
    cache_key = f"analytics:user:{user_id}:None:None"

    if use_cache:
        cached = cache.get(cache_key)
        if cached:
            return Response(cached)

    qs = KPIValue.objects.filter(user=target).select_related('indicator')
    if month_val:
        qs = qs.filter(period_month=month_val)
    if year_val:
        qs = qs.filter(period_year=year_val)

    result = _kpi_aggregate(qs)
    result['user'] = {
        'id':         str(target.id),
        'name':       target.get_full_name(),
        'role':       target.role,
        'department': target.department.name if target.department else None,
        'faculty':    target.faculty.name    if target.faculty    else None,
    }

    if use_cache:
        cache.set(cache_key, result, ANALYTICS_CACHE_TTL)
    return Response(result)


# ──────────────────────────────────────────────────────────────────────────────
#  Аналитика — кафедра
# ──────────────────────────────────────────────────────────────────────────────

@extend_schema(
    parameters=[OpenApiParameter('year', OpenApiTypes.INT, required=False)],
    responses={200: OpenApiTypes.OBJECT},
    summary='KPI кафедры — средний балл и рейтинг преподавателей',
)
@api_view(['GET'])
@perm_classes([permissions.IsAuthenticated])
def analytics_department(request, dept_id):
    from structure.models import Department
    try:
        dept = Department.objects.select_related('faculty').get(id=dept_id)
    except Department.DoesNotExist:
        return Response({"detail": "Кафедра не найдена."}, status=404)

    if request.user.role == 'HEAD_OF_DEPT' and request.user.department != dept:
        return Response({"detail": "Нет доступа."}, status=403)
    if request.user.role == 'DEAN' and request.user.faculty != dept.faculty:
        return Response({"detail": "Нет доступа."}, status=403)
    if request.user.role == 'TEACHER':
        return Response({"detail": "Нет доступа."}, status=403)

    year_val, err = _parse_int_param(request.query_params.get('year'), 'year')
    if err:
        return err

    # LOW-2 FIX: проверка диапазона года
    err = _validate_year(year_val)
    if err:
        return err

    use_cache = (year_val is None)
    cache_key = f"analytics:dept:{dept_id}:None"

    if use_cache:
        cached = cache.get(cache_key)
        if cached:
            return Response(cached)

    qs = KPIValue.objects.filter(
        user__department=dept, status=KPIValueStatus.APPROVED,
    ).select_related('indicator')
    if year_val:
        qs = qs.filter(period_year=year_val)

    rows = list(
        qs.values('user__id', 'user__first_name', 'user__last_name')
        .annotate(score=_weighted_score())
        .order_by('-score')
    )
    scores = [
        {
            'user_id': str(r['user__id']),
            'name':    f"{r['user__last_name']} {r['user__first_name']}",
            'score':   float(r['score']),
        }
        for r in rows
    ]
    n   = len(scores)
    avg = round(sum(s['score'] for s in scores) / n, 2) if n else 0

    result = {
        'department':   dept.name,
        'faculty':      dept.faculty.name,
        'avg_score':    avg,
        'top3':         scores[:3],
        'bottom3':      list(reversed(scores[max(0, n - 3):])),
        'all_teachers': scores,
    }

    if use_cache:
        cache.set(cache_key, result, ANALYTICS_CACHE_TTL)
    return Response(result)


# ──────────────────────────────────────────────────────────────────────────────
#  Аналитика — факультет
# ──────────────────────────────────────────────────────────────────────────────

@extend_schema(
    parameters=[OpenApiParameter('year', OpenApiTypes.INT, required=False)],
    responses={200: OpenApiTypes.OBJECT},
    summary='KPI факультета — сравнение кафедр',
)
@api_view(['GET'])
@perm_classes([permissions.IsAuthenticated])
def analytics_faculty(request, faculty_id):
    from structure.models import Faculty
    try:
        faculty = Faculty.objects.get(id=faculty_id)
    except Faculty.DoesNotExist:
        return Response({"detail": "Факультет не найден."}, status=404)

    if request.user.role == 'DEAN' and request.user.faculty != faculty:
        return Response({"detail": "Нет доступа."}, status=403)
    if request.user.role in {'TEACHER', 'HEAD_OF_DEPT'}:
        return Response({"detail": "Нет доступа."}, status=403)

    year_val, err = _parse_int_param(request.query_params.get('year'), 'year')
    if err:
        return err

    # LOW-2 FIX: проверка диапазона года
    err = _validate_year(year_val)
    if err:
        return err

    use_cache = (year_val is None)
    cache_key = f"analytics:faculty:{faculty_id}:None"

    if use_cache:
        cached = cache.get(cache_key)
        if cached:
            return Response(cached)

    qs = KPIValue.objects.filter(
        user__faculty=faculty, status=KPIValueStatus.APPROVED,
    ).select_related('indicator')
    if year_val:
        qs = qs.filter(period_year=year_val)

    rows = (
        qs.exclude(user__department__isnull=True)
        .values('user__department__id', 'user__department__name')
        .annotate(score=_weighted_score(), teacher_count=Count('user', distinct=True))
        .order_by('-score')
    )

    result = {
        'faculty': faculty.name,
        'departments': [
            {
                'department_id':   str(d['user__department__id']),
                'department_name': d['user__department__name'],
                'total_score':     float(d['score']),
                'teacher_count':   d['teacher_count'],
                'avg_per_teacher': round(float(d['score']) / d['teacher_count'], 2) if d['teacher_count'] else 0,
            }
            for d in rows
        ],
    }

    if use_cache:
        cache.set(cache_key, result, ANALYTICS_CACHE_TTL)
    return Response(result)


# ──────────────────────────────────────────────────────────────────────────────
#  Аналитика — университет
# ──────────────────────────────────────────────────────────────────────────────

@extend_schema(
    parameters=[OpenApiParameter('year', OpenApiTypes.INT, required=False)],
    responses={200: OpenApiTypes.OBJECT},
    summary='Рейтинг факультетов по всему университету',
)
@api_view(['GET'])
@perm_classes([permissions.IsAuthenticated])
def analytics_university(request):
    if request.user.role not in {'RECTOR', 'VICE_RECTOR', 'ADMIN'}:
        return Response({"detail": "Нет доступа."}, status=403)

    year_val, err = _parse_int_param(request.query_params.get('year'), 'year')
    if err:
        return err

    # LOW-2 FIX: проверка диапазона года
    err = _validate_year(year_val)
    if err:
        return err

    use_cache = (year_val is None)
    cache_key = "analytics:university:None"

    if use_cache:
        cached = cache.get(cache_key)
        if cached:
            return Response(cached)

    qs = KPIValue.objects.filter(status=KPIValueStatus.APPROVED).select_related('indicator')
    if year_val:
        qs = qs.filter(period_year=year_val)

    rows = (
        qs.exclude(user__faculty__isnull=True)
        .values('user__faculty__id', 'user__faculty__name')
        .annotate(score=_weighted_score(), teacher_count=Count('user', distinct=True))
        .order_by('-score')
    )

    result = {
        'faculties': [
            {
                'faculty_id':      str(f['user__faculty__id']),
                'faculty_name':    f['user__faculty__name'],
                'total_score':     float(f['score']),
                'teacher_count':   f['teacher_count'],
                'avg_per_teacher': round(float(f['score']) / f['teacher_count'], 2) if f['teacher_count'] else 0,
            }
            for f in rows
        ]
    }

    if use_cache:
        cache.set(cache_key, result, ANALYTICS_CACHE_TTL)
    return Response(result)


# ──────────────────────────────────────────────────────────────────────────────
#  Аналитика — задачи
# ──────────────────────────────────────────────────────────────────────────────

@extend_schema(
    responses={200: OpenApiTypes.OBJECT},
    summary='Статистика задач по зоне ответственности пользователя',
)
@api_view(['GET'])
@perm_classes([permissions.IsAuthenticated])
def analytics_tasks(request):
    from tasks.models import TaskRouting, TaskRoutingStatus

    user = request.user
    qs   = TaskRouting.objects.select_related('task')

    if user.role == 'TEACHER':
        qs = qs.filter(recipient=user)
    elif user.role == 'HEAD_OF_DEPT' and user.department:
        qs = qs.filter(recipient__department=user.department)
    elif user.role == 'DEAN' and user.faculty:
        qs = qs.filter(recipient__faculty=user.faculty)

    counts = qs.aggregate(
        total       = Count('id'),
        completed   = Count('id', filter=Q(status=TaskRoutingStatus.COMPLETED)),
        expired     = Count('id', filter=Q(status=TaskRoutingStatus.EXPIRED)),
        pending     = Count('id', filter=Q(status=TaskRoutingStatus.PENDING)),
        in_progress = Count('id', filter=Q(status=TaskRoutingStatus.IN_PROGRESS)),
        rejected    = Count('id', filter=Q(status=TaskRoutingStatus.REJECTED)),
    )

    completed_qs = qs.filter(status=TaskRoutingStatus.COMPLETED)
    in_time = completed_qs.filter(completed_at__lte=F('task__deadline')).count()
    overdue = completed_qs.filter(completed_at__gt=F('task__deadline')).count()

    return Response({
        'total':             counts['total']       or 0,
        'completed':         counts['completed']   or 0,
        'completed_in_time': in_time,
        'completed_overdue': overdue,
        'expired':           counts['expired']     or 0,
        'pending':           counts['pending']     or 0,
        'in_progress':       counts['in_progress'] or 0,
        'rejected':          counts['rejected']    or 0,
    })
