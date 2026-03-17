"""
analytics_urls.py — Маршруты аналитики согласно ТЗ:

  GET /api/v1/analytics/kpi/user/{uuid}/
  GET /api/v1/analytics/kpi/department/{uuid}/
  GET /api/v1/analytics/kpi/faculty/{uuid}/
  GET /api/v1/analytics/kpi/university/
  GET /api/v1/analytics/tasks/
"""
from django.urls import path
from .views import (
    analytics_user,
    analytics_department,
    analytics_faculty,
    analytics_university,
    analytics_tasks,
)

urlpatterns = [
    path('kpi/user/<uuid:user_id>/',       analytics_user,       name='analytics-kpi-user'),
    path('kpi/department/<uuid:dept_id>/', analytics_department, name='analytics-kpi-department'),
    path('kpi/faculty/<uuid:faculty_id>/', analytics_faculty,    name='analytics-kpi-faculty'),
    path('kpi/university/',                analytics_university, name='analytics-kpi-university'),
    path('tasks/',                         analytics_tasks,      name='analytics-tasks'),
]
