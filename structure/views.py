from rest_framework import viewsets, mixins, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from django_filters.rest_framework import DjangoFilterBackend
from .models import Faculty, Department
from .serializers import FacultySerializer, DepartmentSerializer


class FacultyViewSet(viewsets.ModelViewSet):
    """
    GET    /api/v1/structure/faculties/        — список всех факультетов (с кафедрами)
    GET    /api/v1/structure/faculties/{id}/   — детали факультета
    POST   /api/v1/structure/faculties/        — создать (только ADMIN)
    PUT    /api/v1/structure/faculties/{id}/   — обновить (только ADMIN)
    PATCH  /api/v1/structure/faculties/{id}/   — частично обновить (только ADMIN)
    DELETE /api/v1/structure/faculties/{id}/   — удалить (только ADMIN)
    """
    queryset           = Faculty.objects.prefetch_related('departments').all()
    serializer_class   = FacultySerializer
    permission_classes = [IsAuthenticated]

    def _require_admin(self):
        if self.request.user.role != 'ADMIN':
            raise PermissionDenied("Только администратор может изменять справочник факультетов.")

    def perform_create(self, serializer):
        self._require_admin()
        serializer.save()

    def perform_update(self, serializer):
        self._require_admin()
        serializer.save()

    def perform_destroy(self, instance):
        self._require_admin()
        if instance.departments.exists():
            raise PermissionDenied(
                "Невозможно удалить факультет: к нему привязаны кафедры. "
                "Сначала удалите или перепривяжите кафедры."
            )
        instance.delete()


class DepartmentViewSet(viewsets.ModelViewSet):
    """
    GET    /api/v1/structure/departments/               — все кафедры
    GET    /api/v1/structure/departments/?faculty={id}  — кафедры конкретного факультета
    GET    /api/v1/structure/departments/{id}/          — детали кафедры
    POST   /api/v1/structure/departments/               — создать (только ADMIN)
    PUT    /api/v1/structure/departments/{id}/          — обновить (только ADMIN)
    PATCH  /api/v1/structure/departments/{id}/          — частично обновить (только ADMIN)
    DELETE /api/v1/structure/departments/{id}/          — удалить (только ADMIN)
    """
    queryset           = Department.objects.select_related('faculty').all()
    serializer_class   = DepartmentSerializer
    permission_classes = [IsAuthenticated]
    filter_backends    = [DjangoFilterBackend]
    filterset_fields   = ['faculty']

    def _require_admin(self):
        if self.request.user.role != 'ADMIN':
            raise PermissionDenied("Только администратор может изменять справочник кафедр.")

    def perform_create(self, serializer):
        self._require_admin()
        serializer.save()

    def perform_update(self, serializer):
        self._require_admin()
        serializer.save()

    def perform_destroy(self, instance):
        self._require_admin()
        instance.delete()
