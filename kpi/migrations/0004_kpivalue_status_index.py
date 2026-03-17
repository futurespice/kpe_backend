from django.db import migrations, models


class Migration(migrations.Migration):
    """
    Добавляет db_index=True на поле KPIValue.status.
    Нужен для быстрой фильтрации по статусу в /kpi/values/approvals/ и аналитике.
    """

    dependencies = [
        ('kpi', '0003_kpivalue_period_year_index'),
    ]

    operations = [
        migrations.AlterField(
            model_name='kpivalue',
            name='status',
            field=models.CharField(
                choices=[
                    ('SUBMITTED',    'На рассмотрении'),
                    ('UNDER_REVIEW', 'Изучается'),
                    ('APPROVED',     'Одобрено'),
                    ('REJECTED',     'Отклонено'),
                ],
                db_index=True,
                default='SUBMITTED',
                max_length=20,
                verbose_name='Статус',
            ),
        ),
    ]
