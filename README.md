# Booking Service

Небольшой backend-сервис для записи на встречи. Пользователь создает бронь через REST API, API сохраняет ее в PostgreSQL и отправляет задачу в Celery. Воркер асинхронно подтверждает бронь или переводит ее в `failed`, если имитированный внешний сервис временно недоступен.

## Что внутри

- FastAPI для REST API.
- SQLAlchemy ORM и Alembic для работы с PostgreSQL и миграций.
- Celery + Redis для фоновой обработки.
- JSON-логи для API и воркера.
- Простой in-memory rate limiting на `POST /bookings`.
- Retry воркера с экспоненциальным backoff.
- pytest-тесты, которые запускаются без Docker.

## Быстрый запуск через Docker

Из корня проекта:

```bash
docker-compose up --build
```

Команда поднимет PostgreSQL, Redis, API и Celery worker. API будет доступен на:

```text
http://localhost:8000
```

Проверка:

```bash
curl http://localhost:8000/health
```

Создать бронь:

```bash
curl -X POST http://localhost:8000/bookings \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Aleksey",
    "datetime": "2026-07-01T10:30:00+00:00",
    "service_type": "consultation"
  }'
```

Посмотреть статус:

```bash
curl http://localhost:8000/bookings/1
```

Список броней:

```bash
curl "http://localhost:8000/bookings?status=confirmed&limit=20&offset=0"
```

Отменить pending-бронь:

```bash
curl -X DELETE http://localhost:8000/bookings/1
```

Остановить сервис:

```bash
docker-compose down
```

## Переменные окружения

Для локального запуска Docker Compose уже содержит безопасные значения по умолчанию. Если нужно изменить порты, пароль БД или вероятность ошибки воркера, скопируйте шаблон:

```bash
cp .env.example .env
```

И отредактируйте `.env`.

## Запуск тестов без Docker

Тесты используют временную SQLite-базу, не требуют PostgreSQL, Redis или Docker.

```bash
uv sync --extra dev
uv run pytest
```

Или через Makefile:

```bash
make test
```

## Линтер

```bash
uv run ruff check .
```

Или:

```bash
make lint
```

## Технические решения

### FastAPI

FastAPI выбран из-за простой схемы валидации через Pydantic, понятной структуры эндпоинтов и хорошей совместимости с pytest. Для этого задания синхронного SQLAlchemy достаточно: фоновая асинхронность вынесена в Celery, а API остается простым и предсказуемым.

### SQLAlchemy и Alembic

Хранилище реализовано через ORM, без прямых SQL-запросов. Alembic хранит миграцию создания таблицы `bookings`. В production-стеке используется PostgreSQL, в тестах - SQLite, чтобы `pytest` запускался из корня без поднятого Docker.

### Celery и идемпотентность

После создания брони API отправляет задачу `bookings.process_booking`. Воркер работает только с бронями в статусе `pending`.

Если задачу запустить повторно для уже обработанной брони, воркер просто вернет текущий статус и не отправит уведомление второй раз. Если бронь была удалена до обработки, воркер завершится без ошибки.

### Ошибки внешнего сервиса и retry

Внешний сервис уведомлений здесь замокан логом. Перед подтверждением брони воркер с вероятностью `BOOKING_FAILURE_PROBABILITY` имитирует сбой. Пока лимит retry не исчерпан, задача повторяется с экспоненциальной задержкой. После исчерпания retry бронь получает статус `failed`.

### Rate limiting

На `POST /bookings` добавлен простой in-memory fixed-window limiter. Для тестового задания этого достаточно. В production такой limiter лучше перенести в Redis, чтобы лимит был общим для нескольких API-инстансов.

## API

### `POST /bookings`

Тело запроса:

```json
{
  "name": "Aleksey",
  "datetime": "2026-07-01T10:30:00+00:00",
  "service_type": "consultation"
}
```

Ответ `201 Created`: созданная бронь в статусе `pending`.

### `GET /bookings/{id}`

Возвращает только статус брони:

```json
{
  "id": 1,
  "status": "confirmed"
}
```

### `GET /bookings`

Поддерживает:

- `status`: `pending`, `confirmed`, `failed`
- `limit`: от 1 до 100
- `offset`: от 0

Ответ:

```json
{
  "total": 1,
  "limit": 20,
  "offset": 0,
  "items": []
}
```

### `DELETE /bookings/{id}`

Удаляет бронь только в статусе `pending`. Для `confirmed` или `failed` вернется `409 Conflict`.
