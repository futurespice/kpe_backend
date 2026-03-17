from django.db import migrations, models


class Migration(migrations.Migration):
    """
    Оригинальная миграция — оставляем длинные имена как были применены в БД.
    Не менять: 0004_fix_index_names переименует их в короткие.
    """

    dependencies = [
        ('tasks', '0002_initial'),
    ]

    operations = [
        migrations.AddIndex(
            model_name='taskrouting',
            index=models.Index(
                fields=['recipient', 'status'],
                name='tasks_routing_recipient_status_idx',
            ),
        ),
        migrations.AddIndex(
            model_name='taskrouting',
            index=models.Index(
                fields=['sender', 'status'],
                name='tasks_routing_sender_status_idx',
            ),
        ),
    ]
