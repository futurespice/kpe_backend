from django.db import migrations, models


class Migration(migrations.Migration):
    """
    Переименовываем индексы TaskRouting со старых длинных имён (> 30 символов)
    на короткие — Django требует имена не длиннее 30 символов (models.E034).

    tasks_routing_recipient_status_idx → tr_recipient_status_idx
    tasks_routing_sender_status_idx    → tr_sender_status_idx
    """

    dependencies = [
        ('tasks', '0003_taskrouting_indexes'),
    ]

    operations = [
        migrations.RenameIndex(
            model_name='taskrouting',
            new_name='tr_recipient_status_idx',
            old_name='tasks_routing_recipient_status_idx',
        ),
        migrations.RenameIndex(
            model_name='taskrouting',
            new_name='tr_sender_status_idx',
            old_name='tasks_routing_sender_status_idx',
        ),
    ]
