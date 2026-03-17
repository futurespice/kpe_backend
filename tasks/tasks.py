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

    FIX MED-2: теперь также заполняется поле completed_at.
    Ранее bulk update не устанавливал completed_at=now,
    из-за чего аналитика (completed_in_time / completed_overdue)
    не учитывала просроченные задачи — они имели completed_at=NULL.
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

    count = expired_routes.count()
    if count > 0:
        # FIX MED-2: добавляем completed_at=now
        expired_routes.update(
            status=TaskRoutingStatus.EXPIRED,
            completed_at=now,
        )
        logger.info(f"Marked {count} TaskRouting items as EXPIRED (completed_at={now}).")

    return count
