from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    KPIIndicatorViewSet,
    KPIValueViewSet,
)

router = DefaultRouter()
router.register(r'indicators', KPIIndicatorViewSet, basename='indicators')
router.register(r'values',     KPIValueViewSet,     basename='values')

urlpatterns = [
    path('', include(router.urls)),
]
