# ──────────────────────────────────────────────────────────────────────────────
#  Makefile — удобные команды для разработки KPI OshSU Backend
# ──────────────────────────────────────────────────────────────────────────────

.PHONY: help run migrate seed shell test lint docker-up docker-down docker-logs \
        createsuperuser collectstatic reset-db

# Цвета вывода
GREEN  := \033[32m
YELLOW := \033[33m
RED    := \033[31m
RESET  := \033[0m

help:  ## Показать список доступных команд
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
	awk 'BEGIN {FS = ":.*?## "}; {printf "  $(GREEN)%-22s$(RESET) %s\n", $$1, $$2}'

# ──────────────────────────────────────────────────────────────────────────────
#  Локальная разработка (без Docker)
# ──────────────────────────────────────────────────────────────────────────────

run:  ## Запустить сервер разработки (localhost:8000)
	python manage.py runserver 0.0.0.0:8000

migrate:  ## Применить все миграции
	python manage.py migrate

makemigrations:  ## Создать новые миграции
	python manage.py makemigrations

seed:  ## Заполнить БД начальными данными (факультеты, пользователи, KPI)
	python manage.py seed_db

seed-fresh:  ## Очистить БД и заполнить заново
	python manage.py seed_db --flush

shell:  ## Django shell
	python manage.py shell

createsuperuser:  ## Создать суперпользователя
	python manage.py createsuperuser

collectstatic:  ## Собрать статику
	python manage.py collectstatic --noinput

# ──────────────────────────────────────────────────────────────────────────────
#  Тесты
# ──────────────────────────────────────────────────────────────────────────────

test:  ## Запустить интеграционные тесты (нужен запущенный сервер)
	python test_endpoints.py

pytest:  ## Запустить unit-тесты через pytest
	pytest -v

# ──────────────────────────────────────────────────────────────────────────────
#  Линтинг
# ──────────────────────────────────────────────────────────────────────────────

lint:  ## Проверить стиль кода (flake8)
	flake8 . --max-line-length=120 --exclude=.venv,migrations,__pycache__

# ──────────────────────────────────────────────────────────────────────────────
#  Docker
# ──────────────────────────────────────────────────────────────────────────────

docker-up:  ## Поднять все сервисы в Docker
	docker-compose up -d --build

docker-down:  ## Остановить все сервисы
	docker-compose down

docker-logs:  ## Показать логи сервисов
	docker-compose logs -f web celery_worker

docker-migrate:  ## Применить миграции в Docker
	docker-compose exec web python manage.py migrate

docker-seed:  ## Заполнить БД в Docker
	docker-compose exec web python manage.py seed_db

docker-seed-fresh:  ## Очистить и заполнить БД в Docker
	docker-compose exec web python manage.py seed_db --flush

docker-test:  ## Запустить тесты в Docker
	docker-compose exec web python test_endpoints.py

docker-shell:  ## Django shell в Docker
	docker-compose exec web python manage.py shell

# ──────────────────────────────────────────────────────────────────────────────
#  Утилиты
# ──────────────────────────────────────────────────────────────────────────────

reset-db:  ## ⚠ Полный сброс БД — удаляет db.sqlite3 и пересоздаёт (только для разработки!)
	# FIX: команда больше НЕ удаляет файлы миграций.
	# Удаление 0*.py ломает цепочку зависимостей между приложениями и стирает
	# накопленную историю изменений схемы. Если нужно пересоздать схему —
	# используй: docker-compose down -v && docker-compose up -d (сбрасывает volume)
	@echo "$(YELLOW)⚠  Сбрасываем db.sqlite3 (миграции сохраняются)...$(RESET)"
	rm -f db.sqlite3
	python manage.py migrate
	python manage.py seed_db
	@echo "$(GREEN)✓ БД пересоздана и заполнена.$(RESET)"

nuke-db:  ## ☠ ПОЛНЫЙ снос: удаляет db.sqlite3 + ВСЕ миграции (только если знаешь зачем!)
	@echo "$(RED)☠  Удаляем db.sqlite3 и все миграции. Это необратимо.$(RESET)"
	@read -p "Введи 'yes' для подтверждения: " confirm; \
	if [ "$$confirm" = "yes" ]; then \
		rm -f db.sqlite3; \
		find . -path "*/migrations/0*.py" -not -path "./.venv/*" -delete; \
		python manage.py makemigrations users structure tasks kpi documents core; \
		python manage.py migrate; \
		python manage.py seed_db; \
		echo "$(GREEN)✓ БД пересоздана с нуля.$(RESET)"; \
	else \
		echo "Отменено."; \
	fi

swagger:  ## Открыть Swagger UI в браузере (macOS)
	open http://localhost:8000/api/schema/swagger-ui/
