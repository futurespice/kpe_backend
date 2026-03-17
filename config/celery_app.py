import os
from celery import Celery
from celery.schedules import crontab

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

app = Celery('kpe_backend')

# Читаем конфиг из Django settings (префикс CELERY_)
app.config_from_object('django.conf:settings', namespace='CELERY')

# Автоматически находим tasks.py во всех приложениях
app.autodiscover_tasks()


# ──────────────────────────────────────────────────────────────
#  Расписание периодических задач (celery beat)
# ──────────────────────────────────────────────────────────────
app.conf.beat_schedule = {
    # Каждый час проверяем просроченные задачи
    'check-expired-tasks-every-hour': {
        'task':     'tasks.tasks.check_expired_tasks',
        'schedule': crontab(minute=0, hour='*'),
    },
}

app.conf.timezone = 'Asia/Bishkek'


@app.task(bind=True, ignore_result=True)
def debug_task(self):
    print(f'Request: {self.request!r}')
