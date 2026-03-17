import uuid
import django.db.models.deletion
import documents.models
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='Document',
            fields=[
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('id', models.UUIDField(
                    default=uuid.uuid4, editable=False,
                    primary_key=True, serialize=False,
                )),
                ('title', models.CharField(max_length=255, verbose_name='Название документа')),
                ('file', models.FileField(
                    upload_to=documents.models.document_upload_path,
                    verbose_name='Файл документа',
                )),
                ('academic_year', models.CharField(
                    db_index=True,
                    default=documents.models.get_current_academic_year,
                    help_text="Формат: '2025/2026'",
                    max_length=9,
                    verbose_name='Учебный год',
                )),
                ('description', models.TextField(blank=True, verbose_name='Описание')),
                ('is_archived', models.BooleanField(
                    db_index=True, default=False, verbose_name='В архиве',
                )),
                ('uploaded_by', models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name='uploaded_documents',
                    to=settings.AUTH_USER_MODEL,
                    verbose_name='Загрузил',
                )),
            ],
            options={
                'verbose_name':        'Документ',
                'verbose_name_plural': 'Документы',
                'ordering':            ['-created_at'],
            },
        ),
        migrations.CreateModel(
            name='DocumentApproval',
            fields=[
                ('id', models.UUIDField(
                    default=uuid.uuid4, editable=False,
                    primary_key=True, serialize=False,
                )),
                ('stage', models.CharField(
                    choices=[
                        ('DIRECTOR',       'Директор'),
                        ('METHOD_COUNCIL', 'Методический совет'),
                        ('HEAD_OF_DEPT',   'Заведующий кафедрой'),
                    ],
                    db_index=True,
                    max_length=20,
                    verbose_name='Стадия согласования',
                )),
                ('approved_at', models.DateTimeField(
                    auto_now_add=True, verbose_name='Дата утверждения',
                )),
                ('comment', models.TextField(blank=True, verbose_name='Комментарий')),
                ('document', models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='approvals',
                    to='documents.document',
                    verbose_name='Документ',
                )),
                ('approved_by', models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name='document_approvals',
                    to=settings.AUTH_USER_MODEL,
                    verbose_name='Утвердил',
                )),
            ],
            options={
                'verbose_name':        'Согласование документа',
                'verbose_name_plural': 'Согласования документов',
                'ordering':            ['approved_at'],
            },
        ),
        migrations.AlterUniqueTogether(
            name='documentapproval',
            unique_together={('document', 'stage')},
        ),
    ]
