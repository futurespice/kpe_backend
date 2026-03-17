"""
test_endpoints.py — Интеграционный тест API KPI OshSU.

Запуск (локально, сервер уже поднят):
    python test_endpoints.py

Запуск через docker-compose:
    docker-compose up -d
    python test_endpoints.py

FIX: токены теперь в httpOnly cookies (не в теле ответа).
Используем requests.Session() — она автоматически хранит и отправляет cookies.
Отдельный Bearer-заголовок больше не нужен для сессионных запросов.
"""
import requests
import time
import os
import sys

BASE_URL = "http://localhost:8000/api/v1"

COLORS = {
    'green':  '\033[92m',
    'red':    '\033[91m',
    'yellow': '\033[93m',
    'reset':  '\033[0m',
}

def ok(msg):   print(f"{COLORS['green']}✓ {msg}{COLORS['reset']}")
def fail(msg): print(f"{COLORS['red']}✗ {msg}{COLORS['reset']}"); sys.exit(1)
def info(msg): print(f"{COLORS['yellow']}→ {msg}{COLORS['reset']}")


def wait_for_server():
    info("Ожидаем запуска сервера...")
    for _ in range(20):
        try:
            r = requests.get(f"{BASE_URL}/kpi/indicators/", timeout=3)
            if r.status_code in (200, 401, 403):
                ok("Сервер запущен.")
                return
        except requests.ConnectionError:
            time.sleep(2)
    fail("Сервер не ответил за 40 секунд.")


def seed_db():
    """Создаём тестовые данные через Django shell."""
    info("Заполняем БД тестовыми данными...")
    cmd = (
        'python manage.py shell -c "'
        'from users.models import User, Role;'
        'from structure.models import Faculty, Department;'
        'from tasks.models import Task, TaskRouting;'
        'from kpi.models import KPIValue, KPIIndicator;'
        'TaskRouting.objects.all().delete();'
        'Task.objects.all().delete();'
        'KPIValue.objects.all().delete();'
        'KPIIndicator.objects.all().delete();'
        'User.objects.all().delete();'
        'Faculty.objects.all().delete();'
        'f = Faculty.objects.create(name=\"IT факультет\", short_name=\"IT\");'
        'd = Department.objects.create(name=\"Кафедра ИТ\", faculty=f);'
        'User.objects.create_user(email=\"admin@test.com\", password=\"TestPass123!\", role=Role.ADMIN, first_name=\"Админ\", last_name=\"Тест\");'
        'User.objects.create_user(email=\"rector@test.com\", password=\"TestPass123!\", role=Role.RECTOR, first_name=\"Ректор\", last_name=\"Тест\");'
        'User.objects.create_user(email=\"dean@test.com\", password=\"TestPass123!\", role=Role.DEAN, first_name=\"Декан\", last_name=\"Тест\", faculty=f);'
        'User.objects.create_user(email=\"head@test.com\", password=\"TestPass123!\", role=Role.HEAD_OF_DEPT, first_name=\"Завкаф\", last_name=\"Тест\", department=d, faculty=f);'
        'User.objects.create_user(email=\"teacher@test.com\", password=\"TestPass123!\", role=Role.TEACHER, first_name=\"Препод\", last_name=\"Тест\", department=d, faculty=f);'
        '"'
    )
    os.system(cmd)
    ok("БД заполнена.")


def make_session() -> requests.Session:
    """Создаёт сессию с включёнными cookies (нужны для httpOnly JWT)."""
    s = requests.Session()
    return s


def login(session: requests.Session, email: str, password: str = "TestPass123!") -> dict:
    """
    FIX: токены теперь в httpOnly cookies — session автоматически их сохраняет.
    Из тела ответа берём только данные пользователя (поле 'user').
    """
    r = session.post(f"{BASE_URL}/auth/token/", json={"email": email, "password": password})
    if r.status_code != 200:
        fail(f"Логин {email} не удался ({r.status_code}): {r.text}")
    data = r.json()
    if 'user' not in data:
        fail(f"Ответ логина не содержит 'user': {data}")
    return data['user']


def run_tests():
    wait_for_server()
    seed_db()

    # Каждый пользователь — отдельная сессия с собственными cookies
    admin_session   = make_session()
    rector_session  = make_session()
    dean_session    = make_session()
    head_session    = make_session()
    teacher_session = make_session()

    # ── 1. Логин ────────────────────────────────────────────────────────────────
    info("Тест: Логин")
    admin_user   = login(admin_session,   "admin@test.com")
    rector_user  = login(rector_session,  "rector@test.com")
    dean_user    = login(dean_session,    "dean@test.com")
    head_user    = login(head_session,    "head@test.com")
    teacher_user = login(teacher_session, "teacher@test.com")
    ok(f"Логин работает. Роли: {admin_user['role']}, {rector_user['role']}, "
       f"{dean_user['role']}, {head_user['role']}, {teacher_user['role']}")

    # ── 2. Профиль /me/ ─────────────────────────────────────────────────────────
    info("Тест: GET /auth/users/me/")
    r = teacher_session.get(f"{BASE_URL}/auth/users/me/")
    assert r.status_code == 200, f"me/ вернул {r.status_code}: {r.text}"
    assert r.json()['role'] == 'TEACHER'
    ok("GET /auth/users/me/ работает.")

    # ── 3. Создание пользователя (ADMIN) ─────────────────────────────────────────
    info("Тест: POST /auth/users/ (ADMIN создаёт пользователя)")
    r = admin_session.post(f"{BASE_URL}/auth/users/", json={
        "email":            "newteacher@test.com",
        "password":         "TestPass123!",
        "password_confirm": "TestPass123!",
        "role":             "TEACHER",
        "first_name":       "Новый",
        "last_name":        "Преподаватель",
        "department":       head_user['department_id'],
        "faculty":          head_user['faculty_id'],
    })
    assert r.status_code == 201, f"Создание юзера: {r.status_code}: {r.text}"
    new_teacher_id = r.json()['id']
    ok(f"POST /auth/users/ работает. ID: {new_teacher_id}")

    # ── 4. Запрет создания не-ADMIN ───────────────────────────────────────────────
    info("Тест: POST /auth/users/ (Teacher — должен получить 403)")
    r = teacher_session.post(f"{BASE_URL}/auth/users/", json={
        "email": "hacker@test.com", "password": "TestPass123!",
        "password_confirm": "TestPass123!", "role": "ADMIN",
        "first_name": "X", "last_name": "X",
    })
    assert r.status_code == 403, f"Teacher должен получить 403, получил {r.status_code}"
    ok("403 для не-ADMIN при создании пользователя — корректно.")

    # ── 5. KPI Indicator (ADMIN) ──────────────────────────────────────────────────
    info("Тест: POST /kpi/indicators/ (ADMIN)")
    r = admin_session.post(f"{BASE_URL}/kpi/indicators/", json={
        "name":        "Публикация в Scopus",
        "description": "Статья в журнале Q1-Q2",
        "max_score":   "100.00",
        "weight":      "0.50",
        "category":    "SCIENCE",
    })
    assert r.status_code == 201, f"Создание KPI Indicator: {r.status_code}: {r.text}"
    indicator_id = r.json()['id']
    ok(f"POST /kpi/indicators/ работает. ID: {indicator_id}")

    # ── 6. GET /kpi/indicators/ ───────────────────────────────────────────────────
    info("Тест: GET /kpi/indicators/")
    r = teacher_session.get(f"{BASE_URL}/kpi/indicators/")
    assert r.status_code == 200, f"GET indicators: {r.status_code}"
    ok("GET /kpi/indicators/ работает.")

    # ── 7. POST /kpi/values/ (Teacher) ───────────────────────────────────────────
    info("Тест: POST /kpi/values/ (Teacher подаёт KPI)")
    files = {'evidence_document': ('certificate.pdf', b'%PDF-1.4 test', 'application/pdf')}
    data  = {
        'indicator':       indicator_id,
        'submitted_value': '90.00',
        'period_month':    '3',
        'period_year':     '2025',
    }
    r = teacher_session.post(f"{BASE_URL}/kpi/values/", data=data, files=files)
    assert r.status_code == 201, f"KPI submit: {r.status_code}: {r.text}"
    kpi_value_id = r.json()['id']
    ok(f"POST /kpi/values/ работает. ID: {kpi_value_id}")

    # ── 7а. Дубль KPI — должен получить 400 ──────────────────────────────────────
    info("Тест: Повторная подача того же KPI за тот же период — должен получить 400")
    r = teacher_session.post(f"{BASE_URL}/kpi/values/", data=data)
    assert r.status_code == 400, f"Дубль KPI должен вернуть 400, получил {r.status_code}"
    ok("400 при дублировании KPI за один период — корректно.")

    # ── 8. GET /kpi/values/ (RLS) ─────────────────────────────────────────────────
    info("Тест: GET /kpi/values/ (Teacher видит только своё)")
    r = teacher_session.get(f"{BASE_URL}/kpi/values/")
    assert r.status_code == 200, f"GET /kpi/values/: {r.status_code}"
    ok("GET /kpi/values/ работает.")

    # ── 9. GET /kpi/values/my/ ────────────────────────────────────────────────────
    info("Тест: GET /kpi/values/my/")
    r = teacher_session.get(f"{BASE_URL}/kpi/values/my/")
    assert r.status_code == 200
    assert len(r.json().get('results', [])) > 0, "My values пусто"
    ok("GET /kpi/values/my/ работает.")

    # ── 10. GET /kpi/values/approvals/ (HEAD) ─────────────────────────────────────
    info("Тест: GET /kpi/values/approvals/ (HEAD_OF_DEPT)")
    r = head_session.get(f"{BASE_URL}/kpi/values/approvals/")
    assert r.status_code == 200, f"approvals: {r.status_code}: {r.text}"
    ok("GET /kpi/values/approvals/ работает.")

    # ── 11. PATCH /kpi/values/{id}/approve/ — отрицательный балл должен вернуть 400
    info("Тест: approve с отрицательным approved_value — должен получить 400")
    r = head_session.patch(f"{BASE_URL}/kpi/values/{kpi_value_id}/approve/", json={
        "status":         "APPROVED",
        "approved_value": "-5.00",
    })
    assert r.status_code == 400, f"Отрицательный балл должен вернуть 400, получил {r.status_code}"
    ok("400 при отрицательном approved_value — корректно.")

    # ── 12. PATCH /kpi/values/{id}/approve/ (HEAD утверждает) ─────────────────────
    info("Тест: PATCH /kpi/values/{id}/approve/ (HEAD утверждает)")
    r = head_session.patch(f"{BASE_URL}/kpi/values/{kpi_value_id}/approve/", json={
        "status":         "APPROVED",
        "approved_value": "85.00",
        "comment":        "Отличная работа!",
    })
    assert r.status_code == 200, f"approve: {r.status_code}: {r.text}"
    ok("PATCH /kpi/values/{id}/approve/ работает.")

    # ── 13. POST /tasks/ (Rector создаёт задачу) ──────────────────────────────────
    info("Тест: POST /tasks/ (Rector → Dean)")
    r = rector_session.post(f"{BASE_URL}/tasks/", json={
        "title":         "Подготовить квартальный отчёт",
        "description":   "Заполнить формы за Q1 2025",
        "deadline":      "2026-06-30T18:00:00Z",
        "recipient_ids": [dean_user['id']],
    })
    assert r.status_code == 201, f"create task: {r.status_code}: {r.text}"
    ok("POST /tasks/ работает.")

    # ── 14. GET /tasks/inbox/ (Dean) ──────────────────────────────────────────────
    info("Тест: GET /tasks/inbox/ (Dean)")
    r = dean_session.get(f"{BASE_URL}/tasks/inbox/")
    assert r.status_code == 200
    results = r.json().get('results', [])
    assert len(results) > 0, "Inbox Декана пуст"
    route_id = results[0]['id']
    ok(f"GET /tasks/inbox/ работает. Route ID: {route_id}")

    # ── 15. GET /tasks/outbox/ — только отправленные, не входящие ─────────────────
    info("Тест: GET /tasks/outbox/ (Rector видит только отправленные)")
    r = rector_session.get(f"{BASE_URL}/tasks/outbox/")
    assert r.status_code == 200
    outbox_results = r.json().get('results', [])
    # Задача должна быть в outbox у ректора (он creator/sender)
    assert len(outbox_results) > 0, "Outbox Ректора пуст — исправление outbox не работает"
    ok("GET /tasks/outbox/ возвращает только отправленные задачи.")

    # ── 16. POST /tasks/{id}/delegate/ (Dean → Head) ───────────────────────────────
    info("Тест: POST /tasks/{id}/delegate/ (Dean → Head)")
    r = dean_session.post(f"{BASE_URL}/tasks/{route_id}/delegate/", json={
        "recipient_ids": [head_user['id']],
        "comment":       "Передаю на уровень кафедры",
    })
    assert r.status_code == 201, f"delegate: {r.status_code}: {r.text}"
    ok("POST /tasks/{id}/delegate/ работает.")

    # ── 17. GET /tasks/inbox/ (Head) ──────────────────────────────────────────────
    info("Тест: GET /tasks/inbox/ (Head)")
    r = head_session.get(f"{BASE_URL}/tasks/inbox/")
    assert r.status_code == 200
    head_results = r.json().get('results', [])
    assert len(head_results) > 0, "Inbox Завкафа пуст"
    head_route_id = head_results[0]['id']
    ok("HEAD inbox заполнен после делегирования.")

    # ── 18. PATCH /tasks/{id}/status/ (Head завершает) ────────────────────────────
    info("Тест: PATCH /tasks/{id}/status/ (Head → COMPLETED)")
    r = head_session.patch(f"{BASE_URL}/tasks/{head_route_id}/status/", json={
        "status":            "COMPLETED",
        "completion_report": "Отчёт подготовлен и отправлен.",
    })
    assert r.status_code == 200, f"update_status: {r.status_code}: {r.text}"
    ok("PATCH /tasks/{id}/status/ работает.")

    # ── 19. Аналитика ─────────────────────────────────────────────────────────────
    info("Тест: GET /analytics/kpi/user/{id}/")
    r = head_session.get(f"{BASE_URL}/analytics/kpi/user/{teacher_user['id']}/")
    assert r.status_code == 200, f"analytics user: {r.status_code}: {r.text}"
    assert 'total_score' in r.json()
    ok("GET /analytics/kpi/user/{id}/ работает.")

    info("Тест: GET /analytics/tasks/")
    r = rector_session.get(f"{BASE_URL}/analytics/tasks/")
    assert r.status_code == 200, f"analytics tasks: {r.status_code}: {r.text}"
    assert 'total' in r.json()
    ok("GET /analytics/tasks/ работает.")

    # ── 20. Teacher не может создать задачу HEAD-у ─────────────────────────────────
    info("Тест: Teacher не может назначить задачу HEAD (нарушение иерархии)")
    r = teacher_session.post(f"{BASE_URL}/tasks/", json={
        "title": "Тест",
        "description": "X",
        "deadline": "2026-12-31T00:00:00Z",
        "recipient_ids": [head_user['id']],
    })
    assert r.status_code == 403, f"Teacher должен получить 403, получил {r.status_code}"
    ok("403 для Teacher при создании задачи на HEAD — иерархия работает.")

    # ── 21. Logout ─────────────────────────────────────────────────────────────────
    info("Тест: POST /auth/users/logout/")
    r = teacher_session.post(f"{BASE_URL}/auth/users/logout/", json={})
    assert r.status_code == 200, f"logout: {r.status_code}"
    r = teacher_session.get(f"{BASE_URL}/auth/users/me/")
    assert r.status_code == 401, "После logout должен быть 401"
    ok("Logout работает — cookie очищены.")

    # ── Итог ──────────────────────────────────────────────────────────────────────
    print()
    print(f"{COLORS['green']}{'='*60}")
    print("  ВСЕ ТЕСТЫ ПРОЙДЕНЫ УСПЕШНО!")
    print(f"{'='*60}{COLORS['reset']}")


if __name__ == "__main__":
    run_tests()
