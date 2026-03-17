import logging
from celery import shared_task
from django.utils import timezone
from .models import TaskRouting, TaskRoutingStatus

logger = logging.getLogger(__name__)


@shared_task
def check_expired_tasks():
    """
    Периодическая задача: проверка дедлайнов каждый час.
    Если task.deadline < now() AND status не финальный — ставим EXPIRED.

    LOW-3 FIX: убран лишний SELECT COUNT(*) перед UPDATE.
    Старая схема:
        count = expired_routes.count()   # SELECT COUNT(*)
        if count > 0:
            expired_routes.update(...)   # UPDATE
    Проблема: между двумя запросами часть задач могла быть завершена
    вручную → count был неточным, а лог вводил в заблуждение.

    Новая схема: один UPDATE возвращает количество обновлённых строк.
    Это атомарно и на 1 SQL-запрос дешевле.
    """
    now = timezone.now()

    expired_routes = TaskRouting.objects.filter(
        task__deadline__lt=now,
    ).exclude(
        status__in=[
            TaskRoutingStatus.COMPLETED,
            TaskRoutingStatus.REJECTED,
            TaskRoutingStatus.EXPIRED,
        ]
    )

    # LOW-3 FIX: .update() возвращает число реально обновлённых строк
    count = expired_routes.update(
        status=TaskRoutingStatus.EXPIRED,
        completed_at=now,
    )

    if count > 0:
        logger.info("Marked %d TaskRouting items as EXPIRED (completed_at=%s).", count, now)

    return count
