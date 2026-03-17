from django.conf import settings
from rest_framework import viewsets, mixins, filters, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.exceptions import PermissionDenied
from rest_framework.throttling import AnonRateThrottle
from django_filters.rest_framework import DjangoFilterBackend
from django.contrib.auth import get_user_model

from .serializers import (
    UserSerializer,
    UserCreateSerializer,
    UserUpdateSerializer,
    UserSelfUpdateSerializer,
    CustomTokenObtainPairSerializer,
)
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

User = get_user_model()

GLOBAL_VIEW_ROLES = {'ADMIN', 'RECTOR', 'VICE_RECTOR', 'SCIENCE_DEP', 'STUDENT_AFFAIRS'}

_JWT                 = getattr(settings, 'SIMPLE_JWT', {})
_COOKIE_NAME         = _JWT.get('AUTH_COOKIE',          'access_token')
_COOKIE_REFRESH_NAME = _JWT.get('AUTH_COOKIE_REFRESH',   'refresh_token')
_COOKIE_SECURE       = _JWT.get('AUTH_COOKIE_SECURE',    not settings.DEBUG)
_COOKIE_HTTPONLY     = _JWT.get('AUTH_COOKIE_HTTP_ONLY',  True)
_COOKIE_SAMESITE     = _JWT.get('AUTH_COOKIE_SAMESITE',   'Strict')


# ──────────────────────────────────────────────────────────────────────────────
#  HIGH-4 FIX: отдельный throttle для эндпоинта логина.
#  Глобальный 'anon': '60/minute' позволял делать 60 попыток пароля в минуту
#  с одного IP — это достаточно для брутфорса предсказуемых логинов ОшГУ.
#  LoginRateThrottle ограничивает POST /auth/token/ до 5 запросов в минуту.
#  Ставку можно настроить в settings.DEFAULT_THROTTLE_RATES['login'].
# ──────────────────────────────────────────────────────────────────────────────
class LoginRateThrottle(AnonRateThrottle):
    scope = 'login'


def _set_auth_cookies(response, access: str, refresh: str = None):
    """Устанавливает httpOnly JWT cookies."""
    from datetime import timedelta
    response.set_cookie(
        _COOKIE_NAME,
        access,
        max_age=int(_JWT.get('ACCESS_TOKEN_LIFETIME', timedelta(minutes=15)).total_seconds()),
        httponly=_COOKIE_HTTPONLY,
        secure=_COOKIE_SECURE,
        samesite=_COOKIE_SAMESITE,
        path='/',
    )
    if refresh:
        response.set_cookie(
            _COOKIE_REFRESH_NAME,
            refresh,
            max_age=int(_JWT.get('REFRESH_TOKEN_LIFETIME', timedelta(days=7)).total_seconds()),
            httponly=_COOKIE_HTTPONLY,
            secure=_COOKIE_SECURE,
            samesite=_COOKIE_SAMESITE,
            path='/api/v1/auth/token/refresh/',
        )


def _clear_auth_cookies(response):
    """Очищает auth cookies при logout."""
    response.delete_cookie(_COOKIE_NAME, path='/')
    response.delete_cookie(_COOKIE_REFRESH_NAME, path='/api/v1/auth/token/refresh/')


class CustomTokenObtainPairView(TokenObtainPairView):
    """
    POST /api/v1/auth/token/
    Устанавливает access/refresh как httpOnly cookies.
    В теле ответа возвращаются только данные пользователя.
    """
    serializer_class = CustomTokenObtainPairSerializer
    # HIGH-4 FIX: жёсткий лимит на попытки логина
    throttle_classes = [LoginRateThrottle]

    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        if response.status_code == 200:
            access  = response.data.pop('access',  None)
            refresh = response.data.pop('refresh', None)
            _set_auth_cookies(response, access, refresh)
        return response


class CustomTokenRefreshView(TokenRefreshView):
    """
    POST /api/v1/auth/token/refresh/
    Читает refresh из httpOnly cookie, выставляет новый access в cookie.
    """

    def post(self, request, *args, **kwargs):
        refresh_from_cookie = request.COOKIES.get(_COOKIE_REFRESH_NAME)

        if 'refresh' not in request.data and refresh_from_cookie:
            data = dict(request.data)
            data['refresh'] = refresh_from_cookie

            serializer = self.get_serializer(data=data)
            serializer.is_valid(raise_exception=True)
            resp_data = serializer.validated_data
            response  = Response(resp_data, status=status.HTTP_200_OK)
            access  = response.data.pop('access',  None)
            refresh = response.data.pop('refresh', None)
            _set_auth_cookies(response, access, refresh)
            return response

        response = super().post(request, *args, **kwargs)
        if response.status_code == 200:
            access  = response.data.pop('access',  None)
            refresh = response.data.pop('refresh', None)
            _set_auth_cookies(response, access, refresh)
        return response


class UserViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    queryset = User.objects.select_related('faculty', 'department').all()
    permission_classes = [IsAuthenticated]
    filter_backends    = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields   = ['role', 'faculty', 'department', 'is_active']
    search_fields      = ['last_name', 'first_name', 'email', 'patronymic']
    ordering_fields    = ['last_name', 'first_name', 'email']
    ordering           = ['last_name', 'first_name']

    def get_serializer_class(self):
        if self.action == 'create':
            return UserCreateSerializer
        if self.action in ('update', 'partial_update'):
            return UserUpdateSerializer
        if self.action == 'update_me':
            return UserSelfUpdateSerializer
        return UserSerializer

    def get_queryset(self):
        user = self.request.user
        qs   = super().get_queryset()

        if user.role in GLOBAL_VIEW_ROLES:
            return qs
        if user.role == 'DEAN' and user.faculty:
            return qs.filter(faculty=user.faculty)
        if user.role == 'HEAD_OF_DEPT' and user.department:
            return qs.filter(department=user.department)
        return qs.filter(pk=user.pk)

    def _require_admin(self):
        if self.request.user.role != 'ADMIN':
            raise PermissionDenied("Только администратор может управлять пользователями.")

    @action(detail=False, methods=['get'])
    def me(self, request):
        return Response(UserSerializer(request.user).data)

    @action(detail=False, methods=['patch'], url_path='me/update')
    def update_me(self, request):
        """
        LOW-7 FIX: позволяет любому авторизованному пользователю обновить
        собственные безопасные поля (имя, отчество, телефон).
        Ранее единственным способом изменить данные было обращение к ADMIN,
        что создавало лишнюю нагрузку на администратора.
        Роль, факультет, кафедру и is_active — только ADMIN через PATCH /auth/users/{id}/.
        """
        serializer = UserSelfUpdateSerializer(
            request.user, data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(UserSerializer(request.user).data)

    @action(detail=False, methods=['post'])
    def logout(self, request):
        """Полный logout — токен заносится в blacklist, cookies очищаются."""
        from rest_framework_simplejwt.tokens import RefreshToken
        from rest_framework_simplejwt.exceptions import TokenError

        refresh_token = request.COOKIES.get(_COOKIE_REFRESH_NAME)

        if refresh_token:
            try:
                token = RefreshToken(refresh_token)
                token.blacklist()
            except TokenError:
                pass

        response = Response({"detail": "Выход выполнен."})
        _clear_auth_cookies(response)
        return response

    def create(self, request, *args, **kwargs):
        self._require_admin()
        serializer = UserCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        self._require_admin()
        partial    = kwargs.pop('partial', False)
        instance   = self.get_object()
        serializer = UserUpdateSerializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(UserSerializer(user).data)

    def partial_update(self, request, *args, **kwargs):
        kwargs['partial'] = True
        return self.update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        """Деактивация пользователя (только ADMIN, soft-delete)."""
        self._require_admin()
        instance = self.get_object()

        if instance == request.user:
            return Response(
                {"detail": "Нельзя деактивировать собственный аккаунт."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        instance.is_active = False
        instance.save(update_fields=['is_active'])
        return Response(
            {"detail": f"Пользователь «{instance}» деактивирован."},
            status=status.HTTP_200_OK,
        )
