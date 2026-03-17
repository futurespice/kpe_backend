import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = False   # ← было True — исправлено

    dependencies = [
        ('tasks', '0001_initial'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name='task',
            name='creator',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name='created_tasks',
                to=settings.AUTH_USER_MODEL,
                verbose_name='Создатель',
            ),
        ),
        migrations.AddField(
            model_name='taskrouting',
            name='parent_route',
            field=models.ForeignKey(
                blank=True, null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name='child_routes',
                to='tasks.taskrouting',
                verbose_name='Родительский маршрут',
            ),
        ),
        migrations.AddField(
            model_name='taskrouting',
            name='recipient',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name='received_routes',
                to=settings.AUTH_USER_MODEL,
                verbose_name='Получатель (Исполнитель)',
            ),
        ),
        migrations.AddField(
            model_name='taskrouting',
            name='sender',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name='sent_routes',
                to=settings.AUTH_USER_MODEL,
                verbose_name='Отправитель',
            ),
        ),
        migrations.AddField(
            model_name='taskrouting',
            name='task',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name='routes',
                to='tasks.task',
                verbose_name='Задача',
            ),
        ),
    ]
