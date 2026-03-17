from django.db import migrations, models


class Migration(migrations.Migration):
    """
    evidence_document: убираем NOT NULL ограничение на уровне БД.
    Теперь преподаватель может подать KPI без файла (добавит позже).
    """
    dependencies = [
        ('kpi', '0004_kpivalue_status_index'),
    ]

    operations = [
        migrations.AlterField(
            model_name='kpivalue',
            name='evidence_document',
            field=models.FileField(
                upload_to='kpi/evidence/',
                blank=True, null=True,
                verbose_name='Подтверждающий документ',
            ),
        ),
    ]
