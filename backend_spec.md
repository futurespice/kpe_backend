# Полное техническое задание (Enterprise SRS) на разработку Backend для системы KPI OshSU

---

## 1. ВВЕДЕНИЕ

### 1.1. Назначение документа
Настоящее техническое задание (ТЗ) описывает исчерпывающие требования (функциональные, нефункциональные, архитектурные, интеграционные) к бэкенд-части веб-платформы «Информационная система управления задачами и оценки KPI ОшГУ» (далее — Система). Документ предназначен для разработчиков, QA-инженеров и архитектора инфраструктуры.

### 1.2. Бизнес-цели проекта
1.  **Прозрачность**: Оцифровка документооборота и маршрутизации задач (поручений) от ректората до рядовых преподавателей.
2.  **Эффективность**: Автоматизированный сбор KPI (учебно-методическая, научная, воспитательная работа) для прозрачной рейтинговой и премиальной оценки.
3.  **Контроль исполнительской дисциплины**: Отслеживание сроков (deadlines) выполнения задач на каждом уровне иерархии ВУЗа.

### 1.3. Границы системы (Scope)
Бэкенд системы отвечает за:
*   Управление иерархической структурой пользователей (Институт/Факультет -> Кафедра -> Преподаватель).
*   Реализацию древовидного документооборота с функциями делегирования задач вниз.
*   Хранение и валидацию данных KPI (со значениями и прикреплением файлов).
*   Агрегацию (Rollup) показателей KPI и статистики задач для дашбордов.
*   Рассылку Email/Push-уведомлений о новых задачах и дедлайнах (опционально/на будущее).

---

## 2. АРХИТЕКТУРА И ИНФРАСТРУКТУРА

### 2.1. Технологический стек
*   **Язык**: Python 3.12+ (строгая типизация `mypy`).
*   **Фреймворк**: Django 5.x + Django REST Framework 3.15+.
*   **БД**: PostgreSQL 16 (с поддержкой JSONB и полнотекстового поиска).
*   **Кеш и очереди**: Redis 7.x (для Celery и кеширования Dashboard-ответов).
*   **Брокер фоновых задач**: Celery 5.x (отложенная отправка email, пересчет тяжелых агрегаций).
*   **Веб-сервер**: Gunicorn + Nginx (в качестве Reverse Proxy).
*   **Контейнеризация**: Docker + Docker Compose (Production-ready `Dockerfile`).

### 2.2. Модульная структура (Django Apps)
*   **`core`**: Общие утилиты, абстрактные модели (`TimeStampedModel`), кастомные Exception Handlers.
*   **`users`**: Аутентификация, профили (`CustomUser`), управление ролями.
*   **`structure`**: Факультеты, Кафедры, Институты.
*   **`tasks`**: Задачи, Делегирование (`Task`, `TaskRouting`), комментарии к задачам.
*   **`kpi`**: Справочник критериев, Введенные значения (`KPIValue`), Агрегированная статистика.
*   **`notifications`** (опционально): Логирование уведомлений.

---

## 3. РОЛЕВАЯ МОДЕЛЬ И ПРАВА ДОСТУПА (RBAC & RLS)

Доступ контролируется на уровне DRF Permissions (`IsAuthenticated`, `RoleBasedPermission`) и кастомных QuerySet для реализации Row-Level Security (каждый видит только свои данные).

### 3.1. Описание ролей (Enum: `Role`)
1.  **`ADMIN`**: Системный администратор. CRUD справочников, управление пользователями, весами KPI. Не участвует в workflow задач.
2.  **`RECTOR`**: Корневой узел.
    *   *Права*: Создает задачи на Проректора, Деканов. Видит агрегированную аналитику по всему ВУЗу (KPI и статусы задач). Не получает задач сверху.
3.  **`VICE_RECTOR` (Проректор)**:
    *   *Права*: Получает задачи от `RECTOR`. Делегирует задачи на `DEAN`, `SCIENCE_DEP`, `STUDENT_AFFAIRS`. Видит аналитику ВУЗа.
4.  **`SCIENCE_DEP` (Научная часть) & `STUDENT_AFFAIRS` (Воспитательная часть)**:
    *   *Права*: Создают профильные задачи на `DEAN`. Одобряют профильные KPI. Видят профильную (наука/воспитание) аналитику.
5.  **`DEAN` (Декан)**:
    *   *Права*: Получает задачи сверху. Делегирует задачи на `HEAD_OF_DEPT` (Заведующим) **только своего факультета**. Видит аналитику только по своему `faculty_id`.
6.  **`HEAD_OF_DEPT` (Заведующий кафедрой)**:
    *   *Права*: Получает задачи от `DEAN`. Делегирует на `TEACHER` **только своей кафедры**. Создает собственные задачи для `TEACHER`. Утверждает (Approve/Reject) значения KPI, поданные его преподавателями. Видит аналитику только своего `department_id`.
7.  **`TEACHER` (Преподаватель)**:
    *   *Права*: Получает задачи, берет в работу, отправляет отчет об исполнении (меняет статус на `COMPLETED`). Заполняет свои значения KPI, прикрепляет подтверждающие файлы (pdf, jpg). Видит только свой профиль и свой Inbox.

---

## 4. СТРУКТУРА БАЗЫ ДАННЫХ (ER-Диаграмма / Модели)

### 4.1. Приложение `users`
*   **Модель `User` (Inherits from `AbstractUser`)**
    *   `id` (UUID, Primary Key)
    *   `email` (EmailField, Unique, Indexed)
    *   `password` (Char)
    *   `role` (Varchar, Choices: `ADMIN`, `RECTOR`, `DEAN`, `TEACHER`, и т.д.)
    *   `first_name`, `last_name`, `patronymic` (Varchar 100)
    *   `phone_number` (Varchar 20, null=True)
    *   `faculty` (FK `structure.Faculty`, null=True) - Обязательно для `DEAN`.
    *   `department` (FK `structure.Department`, null=True) - Обязательно для `HEAD` и `TEACHER`.
    *   `is_active` (Boolean, default=True)

### 4.2. Приложение `structure`
*   **Модель `Faculty`**
    *   `id` (UUID)
    *   `name` (Char 255, unique)
    *   `short_name` (Char 50)
*   **Модель `Department`**
    *   `id` (UUID)
    *   `faculty` (FK `Faculty`, related_name='departments', on_delete=CASCADE)
    *   `name` (Char 255)

### 4.3. Приложение `tasks` (Древовидный документооборот)
*   **Модель `Task` (Сущность самого поручения)**
    *   `id` (UUID)
    *   `title` (Char 255)
    *   `description` (Text)
    *   `creator` (FK `User`, related_name='created_tasks')
    *   `deadline` (DateTimeField)
    *   `attachment` (FileField, upload_to='tasks/attachments/', null=True)
    *   `created_at`, `updated_at` (DateTime)
    *   *(Опционально)* `is_global` (Boolean) - если задача на весь ВУЗ.

*   **Модель `TaskRouting` (Узел движения / Исполнитель)**
    *Одна задача `Task` может иметь 10 `TaskRouting` записей, объединяясь в "дерево" делегирования.*
    *   `id` (UUID)
    *   `task` (FK `Task`, related_name='routes', on_delete=CASCADE)
    *   `sender` (FK `User`) - Кто делегировал/назначил.
    *   `recipient` (FK `User`, Indexed) - Кому назначили (Inbox).
    *   `parent_route` (FK `TaskRouting`, null=True, on_delete=CASCADE) - Ссылка на родительский узел дерева (откуда пришло делегирование).
    *   `status` (Char, Choices: `PENDING`, `IN_PROGRESS`, `COMPLETED`, `REJECTED`, `EXPIRED`)
    *   `completion_report` (Text, null=True) - Отчет конечного исполнителя.
    *   `completion_file` (FileField, null=True) - Файл-подтверждение исполнения.
    *   `assigned_at` (DateTime, auto_now_add=True)
    *   `completed_at` (DateTime, null=True)

### 4.4. Приложение `kpi`
*   **Модель `KPIIndicator` (Справочник критериев)**
    *   `id` (UUID)
    *   `name` (Char 255)
    *   `description` (Text)
    *   `max_score` (Decimal 5,2) - Максимально возможный балл по этому критерию.
    *   `weight` (Decimal 3,2) - Вес (например, 0.15).
    *   `category` (Char, Choices: `SCIENCE`, `EDUCATIONAL`, `AFFAIR`)
    *   `is_active` (Bool)

*   **Модель `KPIValue` (Введенные достижения Преподавателем)**
    *   `id` (UUID)
    *   `user` (FK `User`, related_name='kpi_values')
    *   `indicator` (FK `KPIIndicator`)
    *   `submitted_value` (Decimal 5,2) - Баллы, которые запросил преподаватель (от 0 до `max_score`).
    *   `approved_value` (Decimal 5,2, null=True) - Баллы, которые утвердил Завкафедрой (может урезать).
    *   `status` (Char, Choices: `SUBMITTED`, `UNDER_REVIEW`, `APPROVED`, `REJECTED`)
    *   `evidence_document` (FileField, upload_to='kpi/evidence/') - PDF статья/сертификат.
    *   `period_month` (Integer 1-12)
    *   `period_year` (Integer)
    *   `reviewer_comment` (Text, null=True) - Причина отклонения или урезания балла.
    *   `reviewed_by` (FK `User`, null=True) - Кто утвердил (обычно HEAD_OF_DEPT).
    *   `created_at`, `updated_at`

---

## 5. БИЗНЕС-ЛОГИКА (Рабочие процессы)

### 5.1. Жизненный цикл задачи (Inbox / Outbox Flow)
1.  **Инициация**: Проректор делает `POST /api/v1/tasks/`, указывая recipients = `[ID_DEAN_1, ID_DEAN_2]`.
2.  Система создает `Task` (1 шт.) и `TaskRouting` (2 шт. со статусом `PENDING`).
3.  **Получение (Inbox)**: Декан 1 делает `GET /api/v1/tasks/inbox/`. Видит задачу.
4.  **Делегирование**: Декан 1 делает `POST /api/v1/tasks/{routing_id}/delegate/`, передавая Заведующих кафедрами.
    *   Система дочерние создает `TaskRouting` с `parent_route = {routing_id}`.
5.  **Исполнение**: Преподаватель видит задачу, выполняет ее, делает `PATCH /api/v1/tasks/{routing_id}/status/` с payload `{"status": "COMPLETED", "report": "..."}`.
6.  **Авто-закрытие наверх (Каскад)** (Celery Task): Если все дочерние узлы Декана (все завкафы) выполнили задачу, статус его магистрального `routing_id` может автоматически переходить в `IN_PROGRESS` или сигнализировать проректору о 100% выполнении по этому узлу (Прогрессбар).

### 5.2. Флоу оценки KPI (Submit & Approve)
1.  **Подача**: Преподаватель делает `POST /api/v1/kpi/values/` отправляя файл `certificate.pdf`, `indicator_id` и запрашиваемые баллы (напр. 5).
2.  **Обзор (Review)**: Заведующий кафедрой заходит в дашборд и делает `GET /api/v1/kpi/approvals/`. Модификатор QuerySet ограничивает выборку только пользователями `department = current_user.department_id`.
3.  **Утверждение**: Заведующий вызывает `PATCH /api/v1/kpi/values/{id}/approve/` с payload `{"status": "APPROVED", "approved_value": 5.0}`.
4.  **Агрегация (Вычисление KPE)**: KPE преподавателя за месяц рассчитывается в "летучем" режиме (или через View БД): `SUM(KPIValue.approved_value * KPIIndicator.weight)`.

---

## 6. СПЕЦИФИКАЦИЯ REST API (Ожидаемые эндпоинты)

*Базовый URL:* `https://api.oshsu-kpi.kg/api/v1/`
*Формат ответов:* `application/json`

### 6.1. Авторизация (`/auth/`)
*   `POST /auth/token/` — выдает Access (JWT) и Refresh токены + данные профиля (включая роль).
*   `POST /auth/token/refresh/` — обновление JWT.
*   `GET /users/me/` — инфо профиля, привязки к факультету/кафедре.
*   `GET /users/?role=HEAD_OF_DEPT&faculty_id={uuid}` — получение списка для выпадающих списков при делегировании (строгий RLS: Декан видит только своих).

### 6.2. Модуль задач (`/tasks/`)
*   `GET /tasks/inbox/` — Задачи, где юзер = `recipient`. Поддерживает фильтры `?status=PENDING&sort=-created_at`.
*   `GET /tasks/outbox/` — Задачи, которые юзер создал сам ИЛИ делегировал дальше (юзер = `sender`). Включает агрегацию (процент выполнения дочерних элементов).
*   `POST /tasks/` — Создать задачу (Multipart Form Data, если есть файлы, recipients_ids).
*   `GET /tasks/{routing_id}/` — Детали задачи + дерево делегирования ниже по иерархии (если есть права).
*   `POST /tasks/{routing_id}/delegate/` — Передача задачи ниже. (Тело: `{"recipient_ids": [...], "comment": "..."}`). Возвращает 403, если пытаются перескочить иерархию (Декан не может назначить Преподавателю напрямую, огибая Завкаф).
*   `PATCH /tasks/{routing_id}/status/` — Изменение статуса (`COMPLETED/REJECTED`), доп. файл отчета.

### 6.3. Модуль KPI (`/kpi/`)
*   `GET /kpi/indicators/` — Активные критерии оценки.
*   `POST /kpi/indicators/` (Только ADMIN) — Создать. Валидатор: Sum(`weight`) <= 1.0.
*   `POST /kpi/values/` — (Формат: Multipart form-data). Запись результата.
*   `GET /kpi/values/my/` — История (Мои значения).
*   `GET /kpi/approvals/` — (Только HEAD / DEAN). Список ожидающих проверки значений.
*   `PATCH /kpi/values/{id}/approve/` — (Только reviewers). Payload: `{"status": "APPROVED", "approved_value": 10, "comment": ""}`.

### 6.4. Аналитика (`/analytics/`)
*Эндпоинты этой группы используют SQL Aggregations и могут кешироваться в Redis на 30 минут.*
*   `GET /analytics/kpi/user/{uuid}/?month=04&year=2024` — Итог по одному человеку: ИТОГО БАЛЛ, разбивка по категориям науки/воспитания.
*   `GET /analytics/kpi/department/{uuid}/` — Средний KPE преподавателей кафедры, ТОП-3 сотрудника, Хуже-3 сотрудника.
*   `GET /analytics/kpi/faculty/{uuid}/` — Сравнение кафедр внутри факультета.
*   `GET /analytics/kpi/university/` (Только RECTOR/VICE) — Рейтинг факультетов.
*   `GET /analytics/tasks/` — Статистика: Всего задач, Выполнено в срок, Просрочено (Deadline Missed). Позволяет выявлять "узкие горлышки" в исполнительской дисциплине.

---

## 7. НЕФУНКЦИОНАЛЬНЫЕ И СИСТЕМНЫЕ ТРЕБОВАНИЯ

### 7.1. Безопасность (Security)
*   Аутентификация через `HTTP Bearer Token`. Время жизни Access токена — 15 минут, Refresh токена — 7 дней.
*   Пароли хешируются `Argon2` (или `PBKDF2`).
*   **Защита от Insecure Direct Object Reference (IDOR)**:
    *   При попытке `GET /tasks/{routing_id}/` система проверяет: `request.user == routing.recipient OR request.user == routing.sender OR request.user == task.creator`. Иначе `403 Forbidden`.
*   CORS Policy: Разрешен доступ только с домена фронтенда `https://kpi.oshsu.kg` и localhost (для dev-режима).
*   Защита от брутфорса: Throttling в DRF (`AnonRateThrottle`, `UserRateThrottle`).

### 7.2. Валидация данных
*   Веса KPI: На уровне `Model.save()` и `Serializer.validate()` проверяется условие ограничения максимального значения.
*   Валидация файлов: Проверка MIME-типа (разрешены только `application/pdf`, `image/jpeg`, `image/png`). Ограничение размера файла (max 10 MB).
*   Валидация Иерархии: Проверка на уровне DRF Serializer Method: Заведующий кафедрой при создании `Task` или `Delegate` может указать в `recipients` ТОЛЬКО пользователей с `role=TEACHER` и `department_id=current_user.department_id`.

### 7.3. Управление отложенными задачами (Celery)
В системе должен быть настроен брокер `Redis` для фоновых задач (`celery worker` & `celery beat`):
1.  Периодическая задача: Проверка дедлайнов каждый час. Если `TaskRouting.deadline < now() AND status != COMPLETED`, менять статус на `EXPIRED`.
2.  Фоновая задача инвалидации кеша аналитики при аппруве новых KPI-значений.

### 7.4. Требования к производительности
*   Pagination, Filtering, Sorting: Использование `LimitOffsetPagination` или `PageNumberPagination` (по умолчанию 20 элементов). Поддержка `django-filter` для поиска.
*   Оптимизация ORM: Искоренение N+1 Query. Обязательное использование `select_related('creator', 'task')` в сериализаторах задач.
*   Индексы БД: B-Tree индексы на поля `recipient`, `sender`, `status`, `department_id`, `faculty_id`.

### 7.5. Документация разработчика (Developer Experience)
*   API должно быть полностью документировано по стандарту OpenAPI 3.0.
*   Используется пакет `drf-spectacular` для автогенерации Swagger UI (`/api/schema/swagger-ui/`).
*   На каждый эндпоинт в коде должны быть прописаны докстринги и `@extend_schema`.

---

## 8. DEPLOYMENT (Развертывание и CI/CD)

### 8.1. Контейнеризация
Проект должен поставляться с `docker-compose.yml`, включающим:
*   `db` (Postgres 16+)
*   `redis` (Redis 7-alpine)
*   `web` (Django Gunicorn)
*   `celery_worker`
*   `celery_beat`

### 8.2. CI/CD Pipeline (Gitlab CI / GitHub Actions)
1.  **Stage: Lint & Test**: Запуск `flake8`, `mypy`, `black --check`. Запуск unit-тестов `pytest` (требуемое покрытие >75%).
2.  **Stage: Build**: Сборка Docker-образа и публикация в Container Registry.
3.  **Stage: Deploy**: Деплой на staging сервер (SSH, подтягивание новых docker image, автоматическое выполнение `manage.py migrate` и `collectstatic`).

---

## 9. ПЛАН-ГРАФИК И СТРАТЕГИЯ РЕАЛИЗАЦИИ

### Фаза 1: Ядро и Инфраструктура (Спринт 1-2)
*   Настройка репозитория, Docker, PostgreSQL.
*   Построение кастомной модели User, моделей Faculty, Department и JWT Авторизации.
*   Настройка Swagger. Загрузка Seed-данных (фиксов) для тестирования структуры ОшГУ.

### Фаза 2: Модуль Task Engine (Документооборот) (Спринт 3-5)
*   Основа системы: `Task` и `TaskRouting`.
*   Реализация эндпоинтов Inbox / Outbox с поддержкой строгих прав RLS по цепочке вызовов.
*   Написание автоматизированных тестов (PyTest) для проверки запрещенного делегирования через голову или на соседние чужие кафедры.

### Фаза 3: Модуль KPI и Аналитика (Спринт 6-7)
*   Реализация справочника `KPIIndicator`.
*   Логика сабмита данных (`KPIValue`) вместе с интеграцией AWS S3 / Minio (или локального хранилища) для файлов.
*   Разработка функционала проверки Завкафедрами.
*   Построение агрегационных SQL запросов для Dashboard ВУЗа (по факультетам, кафедрам, преподавателям). Подключение Redis кеша.

### Фаза 4: Уведомления и Production-реди (Спринт 8)
*   Подключение Celery для проверки просроченных дедлайнов задач.
*   Финальное профилирование БД (поиск бутылочных горлышек через `django-debug-toolbar` / `Silk`).
*   Deploy на боевой сервер ОшГУ. Передача исходных кодов и Postman-коллекций фронтенд-команде.

**--- КОНЕЦ ДОКУМЕНТА ---**
