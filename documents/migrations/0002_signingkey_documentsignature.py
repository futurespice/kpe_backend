import uuid
import django.db.models.deletion
import documents.models
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('documents', '0001_initial'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        # ── SigningKey ────────────────────────────────────────────────────────
        migrations.CreateModel(
            name='SigningKey',
            fields=[
                ('id', models.UUIDField(
                    default=uuid.uuid4, editable=False,
                    primary_key=True, serialize=False,
                )),
                ('private_key_pem', models.TextField(verbose_name='Приватный ключ (PEM)')),
                ('public_key_pem',  models.TextField(verbose_name='Публичный ключ (PEM)')),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('user', models.OneToOneField(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='signing_key',
                    to=settings.AUTH_USER_MODEL,
                    verbose_name='Пользователь',
                )),
            ],
            options={
                'verbose_name':        'Ключ подписи',
                'verbose_name_plural': 'Ключи подписей',
            },
        ),

        # ── DocumentSignature ─────────────────────────────────────────────────
        migrations.CreateModel(
            name='DocumentSignature',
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
                    verbose_name='Стадия',
                )),
                ('file_hash', models.CharField(
                    max_length=64,
                    verbose_name='SHA-256 хэш файла',
                    help_text='Hex-строка SHA-256. Изменение файла инвалидирует подпись.',
                )),
                ('signature_b64',  models.TextField(verbose_name='Цифровая подпись (Base64 RSA-PSS)')),
                ('public_key_pem', models.TextField(verbose_name='Публичный ключ подписанта (PEM)')),
                ('verification_code', models.UUIDField(
                    default=uuid.uuid4,
                    unique=True,
                    db_index=True,
                    verbose_name='Код верификации',
                    help_text='UUID для публичной проверки подлинности документа.',
                )),
                ('signed_at', models.DateTimeField(auto_now_add=True, verbose_name='Дата подписания')),
                ('stamped_file', models.FileField(
                    blank=True, null=True,
                    upload_to=documents.models.signed_document_upload_path,
                    verbose_name='PDF со штампами',
                )),
                ('approval', models.OneToOneField(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='signature',
                    to='documents.documentapproval',
                    verbose_name='Согласование',
                )),
                ('document', models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='signatures',
                    to='documents.document',
                    verbose_name='Документ',
                )),
                ('signer', models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name='document_signatures',
                    to=settings.AUTH_USER_MODEL,
                    verbose_name='Подписант',
                )),
            ],
            options={
                'verbose_name':        'Цифровая подпись документа',
                'verbose_name_plural': 'Цифровые подписи документов',
                'ordering':            ['signed_at'],
            },
        ),
        migrations.AlterUniqueTogether(
            name='documentsignature',
            unique_together={('document', 'stage')},
        ),
    ]
