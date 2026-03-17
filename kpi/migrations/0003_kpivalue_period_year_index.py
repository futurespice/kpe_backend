from django.db import migrations, models


class Migration(migrations.Migration):
    """
    Добавляет db_index на period_year (нужен для быстрой фильтрации
    по учебному году в аналитических запросах).
    """

    dependencies = [
        ('kpi', '0002_initial'),
    ]

    operations = [
        migrations.AlterField(
            model_name='kpivalue',
            name='period_year',
            field=models.IntegerField(verbose_name='Год', db_index=True),
        ),
    ]
