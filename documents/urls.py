from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import DocumentViewSet, verify_document, crypto_status

router = DefaultRouter()
router.register(r'', DocumentViewSet, basename='documents')

urlpatterns = [
    path('', include(router.urls)),

    # Публичный эндпоинт верификации — открывается по QR-коду со штампа
    path('verify/<uuid:verification_code>/', verify_document, name='document-verify'),

    # Диагностика: проверяет установлены ли все крипто-зависимости
    path('crypto-status/', crypto_status, name='document-crypto-status'),
]
