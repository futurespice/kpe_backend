import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = False   # ← было True — исправлено

    dependencies = [
        ('kpi', '0001_initial'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name='kpivalue',
            name='reviewed_by',
            field=models.ForeignKey(
                blank=True, null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='reviewed_kpi_values',
                to=settings.AUTH_USER_MODEL,
                verbose_name='Проверяющий',
            ),
        ),
        migrations.AddField(
            model_name='kpivalue',
            name='user',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name='kpi_values',
                to=settings.AUTH_USER_MODEL,
                verbose_name='Преподаватель',
            ),
        ),
    ]
