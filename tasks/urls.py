from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import TaskRoutingViewSet

router = DefaultRouter()
router.register(r'', TaskRoutingViewSet, basename='tasks')

# DefaultRouter автоматически подключает:
#   GET  /tasks/                → list   (нет — нет ListModelMixin)
#   POST /tasks/                → create (есть — метод create() определён в ViewSet)
#   GET  /tasks/{pk}/           → retrieve (есть — RetrieveModelMixin)
#   POST /tasks/{pk}/delegate/  → delegate action
#   PATCH /tasks/{pk}/status/   → update_status action
#   GET  /tasks/inbox/          → inbox action
#   GET  /tasks/outbox/         → outbox action

urlpatterns = [
    path('', include(router.urls)),
]
