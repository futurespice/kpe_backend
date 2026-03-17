"""
Migration: добавляем related_name='users' на ForeignKey faculty и department в User.
related_name влияет только на Python API (faculty.users.all()), не меняет схему БД —
поэтому migration содержит только AlterField без SQL-операций.
"""
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('structure', '0001_initial'),
        ('users', '0001_initial'),
    ]

    operations = [
        migrations.AlterField(
            model_name='user',
            name='faculty',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='users',
                to='structure.faculty',
                verbose_name='Факультет',
            ),
        ),
        migrations.AlterField(
            model_name='user',
            name='department',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='users',
                to='structure.department',
                verbose_name='Кафедра',
            ),
        ),
    ]
