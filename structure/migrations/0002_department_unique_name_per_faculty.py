"""
Migration: добавляем unique_together для Department.
Запрещает создание двух кафедр с одинаковым именем в одном факультете.
"""
from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('structure', '0001_initial'),
    ]

    operations = [
        migrations.AlterUniqueTogether(
            name='department',
            unique_together={('faculty', 'name')},
        ),
    ]
