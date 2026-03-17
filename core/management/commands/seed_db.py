"""
management/commands/seed_db.py
──────────────────────────────
Команда для первоначального заполнения базы данных ОшГУ.

Использование:
    python manage.py seed_db              — создаёт данные (пропускает существующих)
    python manage.py seed_db --flush      — очищает БД и заполняет заново
"""

from django.core.management.base import BaseCommand
from django.db import transaction

DEFAULT_PASSWORD = 'KpiOshSU2025!'

FACULTIES = [
    {
        'name':       'Институт информационных технологий',
        'short_name': 'ИИТ',
        'departments': [
            'Кафедра информатики и программирования',
            'Кафедра прикладной математики',
            'Кафедра вычислительной техники',
        ],
    },
    {
        'name':       'Экономика, Бизнес и Менеджмент',
        'short_name': 'ЭБМ',
        'departments': [
            'Кафедра экономической теории',
            'Кафедра менеджмента и маркетинга',
            'Кафедра бухгалтерского учёта',
        ],
    },
    {
        'name':       'Юридический институт',
        'short_name': 'ЮИ',
        'departments': [
            'Кафедра гражданского права',
            'Кафедра уголовного права',
        ],
    },
    {
        'name':       'Факультет естественных наук',
        'short_name': 'ФЕН',
        'departments': [
            'Кафедра биологии',
            'Кафедра химии',
            'Кафедра физики',
        ],
    },
]

KPI_INDICATORS = [
    {
        'name':        'Публикация в журнале Scopus / Web of Science',
        'description': 'Статья в международном индексируемом журнале Q1–Q2.',
        'max_score':   100.00,
        'weight':      0.25,
        'category':    'SCIENCE',
    },
    {
        'name':        'Публикация в РИНЦ',
        'description': 'Статья в журнале российского индекса научного цитирования.',
        'max_score':   50.00,
        'weight':      0.10,
        'category':    'SCIENCE',
    },
    {
        'name':        'Монография / учебное пособие',
        'description': 'Авторская монография или учебник с грифом.',
        'max_score':   80.00,
        'weight':      0.15,
        'category':    'SCIENCE',
    },
    {
        'name':        'Разработка УМКД',
        'description': 'Создание нового или обновление существующего УМКД по дисциплине.',
        'max_score':   40.00,
        'weight':      0.15,
        'category':    'EDUCATIONAL',
    },
    {
        'name':        'Участие в методической конференции',
        'description': 'Доклад или публикация на методической конференции.',
        'max_score':   30.00,
        'weight':      0.10,
        'category':    'EDUCATIONAL',
    },
    {
        'name':        'Повышение квалификации',
        'description': 'Прохождение курсов повышения квалификации (от 72 часов).',
        'max_score':   20.00,
        'weight':      0.10,
        'category':    'EDUCATIONAL',
    },
    {
        'name':        'Руководство студенческими организациями',
        'description': 'Куратор студенческого клуба / кружка / волонтёрского отряда.',
        'max_score':   30.00,
        'weight':      0.10,
        'category':    'AFFAIR',
    },
    {
        'name':        'Организация воспитательных мероприятий',
        'description': 'Проведение факультетских/университетских мероприятий.',
        'max_score':   20.00,
        'weight':      0.05,
        'category':    'AFFAIR',
    },
]

# short_name факультета используется как ключ в faculty_map
USERS_BLUEPRINT = [
    # ─ Ректорат ─
    {'email': 'rector@oshsu.kg',    'role': 'RECTOR',          'last_name': 'Жалилов',    'first_name': 'Акрам',     'patronymic': 'Камалович',    'faculty': None,  'dept': None},
    {'email': 'vr1@oshsu.kg',       'role': 'VICE_RECTOR',     'last_name': 'Бейшекеев',  'first_name': 'Нурлан',    'patronymic': 'Токонович',    'faculty': None,  'dept': None},
    {'email': 'science@oshsu.kg',   'role': 'SCIENCE_DEP',     'last_name': 'Абдыраев',   'first_name': 'Санжар',    'patronymic': 'Маратович',    'faculty': None,  'dept': None},
    {'email': 'affairs@oshsu.kg',   'role': 'STUDENT_AFFAIRS', 'last_name': 'Касымова',   'first_name': 'Гульнара',  'patronymic': 'Исмаиловна',   'faculty': None,  'dept': None},
    # ─ ИИТ ─
    {'email': 'dean.iit@oshsu.kg',  'role': 'DEAN',            'last_name': 'Садыков',    'first_name': 'Бахтиёр',   'patronymic': 'Эргашевич',    'faculty': 'ИИТ', 'dept': None},
    {'email': 'head.cs@oshsu.kg',   'role': 'HEAD_OF_DEPT',    'last_name': 'Токтосунов', 'first_name': 'Эрлан',     'patronymic': 'Асанбекович',  'faculty': 'ИИТ', 'dept': 'Кафедра информатики и программирования'},
    {'email': 'teacher1@oshsu.kg',  'role': 'TEACHER',         'last_name': 'Мамытбеков', 'first_name': 'Азамат',    'patronymic': 'Курбанович',   'faculty': 'ИИТ', 'dept': 'Кафедра информатики и программирования'},
    {'email': 'teacher2@oshsu.kg',  'role': 'TEACHER',         'last_name': 'Кенжеева',   'first_name': 'Айгуль',    'patronymic': 'Орозовна',     'faculty': 'ИИТ', 'dept': 'Кафедра информатики и программирования'},
    {'email': 'head.math@oshsu.kg', 'role': 'HEAD_OF_DEPT',    'last_name': 'Усубалиев',  'first_name': 'Чолпонбек', 'patronymic': 'Нурмаматович', 'faculty': 'ИИТ', 'dept': 'Кафедра прикладной математики'},
    {'email': 'teacher3@oshsu.kg',  'role': 'TEACHER',         'last_name': 'Айтматова',  'first_name': 'Зарина',    'patronymic': 'Давронбековна','faculty': 'ИИТ', 'dept': 'Кафедра прикладной математики'},
    # ─ ЭБМ ─
    {'email': 'dean.ebm@oshsu.kg',  'role': 'DEAN',            'last_name': 'Тилекматов', 'first_name': 'Шамши',     'patronymic': 'Кадырович',    'faculty': 'ЭБМ', 'dept': None},
    {'email': 'head.econ@oshsu.kg', 'role': 'HEAD_OF_DEPT',    'last_name': 'Калмуратов', 'first_name': 'Руслан',    'patronymic': 'Маратович',    'faculty': 'ЭБМ', 'dept': 'Кафедра экономической теории'},
    {'email': 'teacher4@oshsu.kg',  'role': 'TEACHER',         'last_name': 'Мусаева',    'first_name': 'Нилуфар',   'patronymic': 'Алиевна',      'faculty': 'ЭБМ', 'dept': 'Кафедра экономической теории'},
    # ─ ADMIN ─
    {'email': 'admin@oshsu.kg',     'role': 'ADMIN',           'last_name': 'Администратор','first_name': 'Системный','patronymic': '',             'faculty': None,  'dept': None},
]


class Command(BaseCommand):
    help = 'Заполняет БД начальными данными ОшГУ (факультеты, кафедры, пользователи, KPI-критерии)'

    def add_arguments(self, parser):
        parser.add_argument(
            '--flush',
            action='store_true',
            help='Очистить все данные перед заполнением',
        )

    def handle(self, *args, **options):
        if options['flush']:
            self._flush()

        self.stdout.write(self.style.MIGRATE_HEADING('\n══ Seed DB: ОшГУ KPI ══\n'))

        with transaction.atomic():
            faculty_map = self._seed_structure()
            self._seed_indicators()
            self._seed_users(faculty_map)

        self.stdout.write(self.style.SUCCESS('\n✓ База данных успешно заполнена!\n'))
        self.stdout.write(f'  Пароль всех тестовых пользователей: {DEFAULT_PASSWORD}\n')
        self.stdout.write('  Swagger UI: http://localhost:8000/api/schema/swagger-ui/\n')
        self.stdout.write('  Admin:      http://localhost:8000/admin/\n\n')

    # ──────────────────────────────────────────────────────────────────────────

    def _flush(self):
        from tasks.models import TaskRouting, Task
        from kpi.models import KPIValue, KPIIndicator
        from documents.models import DocumentSignature, DocumentApproval, Document, SigningKey
        from users.models import User
        from structure.models import Department, Faculty

        self.stdout.write(self.style.WARNING('  → Очищаем таблицы...'))
        DocumentSignature.objects.all().delete()
        DocumentApproval.objects.all().delete()
        Document.objects.all().delete()
        SigningKey.objects.all().delete()
        TaskRouting.objects.all().delete()
        Task.objects.all().delete()
        KPIValue.objects.all().delete()
        KPIIndicator.objects.all().delete()
        User.objects.all().delete()
        Department.objects.all().delete()
        Faculty.objects.all().delete()
        self.stdout.write(self.style.SUCCESS('  ✓ Таблицы очищены.'))

    def _seed_structure(self) -> dict:
        from structure.models import Faculty, Department

        faculty_map = {}
        created_f = updated_f = created_d = 0

        for fdata in FACULTIES:
            faculty, f_created = Faculty.objects.update_or_create(
                name=fdata['name'],
                defaults={'short_name': fdata['short_name']},
            )
            faculty_map[fdata['short_name']] = faculty
            if f_created:
                created_f += 1
            else:
                updated_f += 1

            for dname in fdata['departments']:
                _, d_created = Department.objects.get_or_create(
                    name=dname, faculty=faculty,
                )
                if d_created:
                    created_d += 1

        self.stdout.write(
            f'  Факультеты: +{created_f} создано, {updated_f} обновлено | '
            f'Кафедры: +{created_d} создано'
        )
        return faculty_map

    def _seed_indicators(self):
        from kpi.models import KPIIndicator

        created = updated = 0
        for idata in KPI_INDICATORS:
            _, i_created = KPIIndicator.objects.update_or_create(
                name=idata['name'],
                defaults={
                    'description': idata['description'],
                    'max_score':   idata['max_score'],
                    'weight':      idata['weight'],
                    'category':    idata['category'],
                    'is_active':   True,
                },
            )
            if i_created:
                created += 1
            else:
                updated += 1

        self.stdout.write(f'  KPI критерии: +{created} создано, {updated} обновлено')

    def _seed_users(self, faculty_map: dict):
        """
        Создаёт пользователей через User.objects.create_user() — это ОБЯЗАТЕЛЬНО,
        так как CustomUserManager автоматически генерирует уникальный username из email.
        Прямой вызов User(...).save() обходит менеджер → username = '' → IntegrityError.
        """
        from users.models import User
        from structure.models import Department

        created = skipped = 0

        for udata in USERS_BLUEPRINT:
            # Пропускаем если уже существует
            if User.objects.filter(email=udata['email']).exists():
                skipped += 1
                continue

            # Определяем факультет
            faculty = None
            if udata.get('faculty'):
                faculty = faculty_map.get(udata['faculty'])

            # Определяем кафедру
            department = None
            if udata.get('dept') and faculty:
                try:
                    department = Department.objects.get(name=udata['dept'], faculty=faculty)
                except Department.DoesNotExist:
                    self.stdout.write(
                        self.style.WARNING(f"  ⚠ Кафедра не найдена: {udata['dept']}")
                    )

            # ── КЛЮЧЕВОЙ FIX: используем менеджер, а не User() напрямую ──────
            # create_user() вызывает _generate_username() → уникальный username
            extra = {
                'role':       udata['role'],
                'first_name': udata['first_name'],
                'last_name':  udata['last_name'],
                'patronymic': udata.get('patronymic', ''),
                'is_active':  True,
            }
            if faculty:
                extra['faculty'] = faculty
            if department:
                extra['department'] = department
            if udata['role'] == 'ADMIN':
                extra['is_staff']     = True
                extra['is_superuser'] = True

            User.objects.create_user(
                email    = udata['email'],
                password = DEFAULT_PASSWORD,
                **extra,
            )
            created += 1

        self.stdout.write(f'  Пользователи: +{created} создано, {skipped} уже существуют')

        if created > 0:
            self.stdout.write('')
            self.stdout.write('  ┌─────────────────────────────────────────────────────────┐')
            self.stdout.write('  │  Email                           Роль                   │')
            self.stdout.write('  ├─────────────────────────────────────────────────────────┤')
            for u in USERS_BLUEPRINT:
                email = u['email'].ljust(33)
                role  = u['role']
                self.stdout.write(f'  │  {email}{role:<24}│')
            self.stdout.write('  └─────────────────────────────────────────────────────────┘')
