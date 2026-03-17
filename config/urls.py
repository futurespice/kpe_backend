from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView
from core.views import health_check

urlpatterns = [
    path('admin/', admin.site.urls),

    # Health check — для балансировщиков и Docker HEALTHCHECK (без авторизации)
    path('api/v1/health/', health_check, name='health-check'),

    # Swagger / OpenAPI
    path('api/schema/',            SpectacularAPIView.as_view(),                      name='schema'),
    path('api/schema/swagger-ui/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
    path('api/schema/redoc/',      SpectacularRedocView.as_view(url_name='schema'),   name='redoc'),

    # Auth & Users
    path('api/v1/auth/',       include('users.urls')),

    # Structure (Faculties, Departments)
    path('api/v1/structure/',  include('structure.urls')),

    # Tasks (Inbox, Outbox, Delegate, Status)
    path('api/v1/tasks/',      include('tasks.urls')),

    # KPI (Indicators, Values, Approvals)
    path('api/v1/kpi/',        include('kpi.urls')),

    # Analytics
    path('api/v1/analytics/',  include('kpi.analytics_urls')),

    # Documents (Upload, Approve, Digital Signature)
    path('api/v1/documents/',  include('documents.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
