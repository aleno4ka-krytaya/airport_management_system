# Airport Management System

Учебная информационная система аэропорта. Стек: Python 3.12, FastAPI, SQLAlchemy 2, PostgreSQL 16, JWT, RBAC, HTML/CSS/JavaScript, Docker Compose, pytest.

## Быстрый запуск
1. Скопируйте `.env.example` в `.env`.
2. Выполните `docker compose up --build -d`.
3. Откройте http://localhost:8081 (веб-интерфейс), http://localhost:8000/docs (Swagger).
4. Создайте администратора:
   `docker compose exec api python -m app.seed_admin`
   Логин `admin`, пароль задаётся переменной `ADMIN_PASSWORD` (по умолчанию `ChangeMe123!`).

## Локальный запуск без Docker
- Установите PostgreSQL и создайте БД `airport`.
- `python -m venv .venv`
- Windows: `.venv\Scripts\Activate.ps1`; Linux/macOS: `source .venv/bin/activate`
- `pip install -r requirements.txt`
- Скопируйте `.env.example` в `.env`, настройте `DATABASE_URL`.
- `python -m app.seed_admin`
- `uvicorn app.main:app --reload`

## Тесты
`pytest -q`
Тесты бизнес-логики и RBAC работают на SQLite in-memory, PostgreSQL для них не требуется.

## Публикация на Render и GitHub Pages

Код хранится в GitHub. Render берёт из репозитория `render.yaml` и запускает API с PostgreSQL. GitHub Pages публикует интерфейс, который обращается к API Render по HTTPS.

1. Загрузите код в репозиторий GitHub с основной веткой `main`. Проверьте, что в коммит не попали `.env`, пароли и резервные копии базы.
2. В панели Render выберите **New → Blueprint**, подключите этот репозиторий и подтвердите создание сервиса и PostgreSQL. Задайте `ADMIN_PASSWORD` (уникальный пароль из 16–128 символов) и `CORS_ORIGIN` (например, `https://my-login.github.io`, без имени репозитория). Render сгенерирует `JWT_SECRET` и подставит адрес базы. Первый запуск создаёт схему и пользователя `admin`.
3. После запуска откройте `https://<имя-сервиса>.onrender.com/health`. Для учебных записей добавьте в Render переменную `LOAD_DEMO_DATA=1`. При следующем запуске сервис добавит демонстрационные рейсы, пассажиров и багаж. Локальная база при публикации не копируется.
4. В GitHub откройте **Settings → Pages** и выберите **GitHub Actions**. Затем в **Settings → Secrets and variables → Actions → Variables** создайте `RENDER_API_URL` со значением `https://<имя-сервиса>.onrender.com` без пути и без `/api`.
5. Во вкладке **Actions** запустите **Publish airport website** через **Run workflow**. URL появится в результате публикации и в **Settings → Pages**. Откройте его и проверьте табло, вход и PDF в аналитике.

Render Blueprint использует бесплатные планы для учебного запуска. Проверьте актуальные ограничения и срок хранения базы перед публикацией. [Render Free](https://render.com/docs/free)

## Роли
- DISPATCHER: управление расписанием, рейсами, терминалами и выходами.
- CHECKIN_AGENT: пассажиры, билеты, регистрация, посадочные талоны, багаж, претензии.
- SECURITY_INSPECTOR: проведение и просмотр досмотров.
- PASSENGER: публичное табло и собственные билеты/багаж/претензии.
- DB_ADMIN: пользователи, аудит, резервное копирование, администрирование и отчёты.

Доступ проверяется на сервере через зависимости `require_roles`; скрытие пунктов меню — только дополнительная мера интерфейса.

## Состав проекта
- `app/` — FastAPI, модели, схемы, безопасность, маршруты и бизнес-логика.
- `database/` — PostgreSQL DDL, процедуры, представления и тестовые данные.
- `frontend/` — адаптивный интерфейс аэропортового стиля.
- `notification_service/` — отдельный микросервис уведомлений.
- `tests/` — автоматические тесты.
- `scripts/` — резервное копирование и восстановление.
- `.github/workflows/` — CI для тестов и проверки компиляции.
- `docs/` — архитектура, ER-модель в draw.io, описание API и план 10 недель.

## Учебные ограничения
Перед эксплуатацией в реальном аэропорту потребуются аудит безопасности, интеграция с внешними авиационными системами, настройка TLS/секретов, полноценный брокер сообщений, политики хранения персональных данных и отказоустойчивый PostgreSQL-кластер.
