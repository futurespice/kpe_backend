"""
Migration: добавляем unique_together для KPIValue.
Запрещает повторную подачу одного критерия за один месяц одним пользователем.
"""
from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('kpi', '0005_kpivalue_evidence_optional'),
    ]

    operations = [
        migrations.AlterUniqueTogether(
            name='kpivalue',
            unique_together={('user', 'indicator', 'period_month', 'period_year')},
        ),
    ]
