# Лабораторная работа №2: интеграционное тестирование сервисов (PostgreSQL + Kafka + Testcontainers)

## Цель
На практике понять суть тестирования корректности взаимодействия отдельных сервисов, познакомиться с фреймворком Testcontainers, фабриками через `factory-boy` и техникой изолированных окружений с Apache Kafka и PostgreSQL.

## Архитектура
Реализовано два микросервиса:

1. **orders** — принимает заказ, сохраняет его в PostgreSQL и отправляет событие о новом заказе в Kafka.
2. **notifications** — 소비т очередь Kafka, получает события о новых заказах и логирует информацию.

Взаимодействие проверяется тестом по сценарию:
**запись в БД → отправка сообщения в Kafka → чтение сообщения из Kafka**.

## Структура репозитория
```
app/
  models.py     # SQLAlchemy-модель Order (id, item_name, quantity)
  db.py         # SQLAlchemy-движок и фабрика сессий
  kafka.py      # производитель и консьюмер Kafka (с JSON-сериализацией)
  orders.py     # сервис заказов: сохранение в БД + публикация в Kafka
  notifications.py  # сервис уведомлений: чтение из Kafka + логирование
tests/
  conftest.py   # фикстуры Testcontainers (PostgreSQL, Kafka, сессия БД)
  factories.py  # factory-boy-фабрика OrderFactory
  test_order_flow.py  # сквозной интеграционный тест
pyproject.toml  # зависимости и настройка pytest
```

## Требования
- Docker Desktop / Docker Engine (для Testcontainers)
- Python 3.12+
- Установленные зависимости проекта

## Инструкция по демонстрации работоспособности

### 1. Установите Docker
Убедитесь, что Docker установлен и запущен:
```bash
docker --version
docker compose version
```

### 2. Создайте и настройте виртуальное окружение
```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # Linux / macOS
```

### 3. Установите зависимости
```bash
pip install --upgrade pip
pip install -e .
pip install ".[dev]"
```
Установленные пакеты: `sqlalchemy`, `psycopg2-binary`, `kafka-python-ng`, `pytest`, `factory-boy`, `testcontainers[postgres,kafka]`.

### 4. Запустите тест
Из корня репозитория:
```bash
pytest tests/test_order_flow.py -v
```
Тест поднимает изолированные контейнеры PostgreSQL и Kafka через Testcontainers (внешние локальные СУБД и брокер не требуются), создаёт тестовые данные через `factory-boy`, вызывает сервис `orders`, проверяет запись в БД, вызывает сервис `notifications`, читает сообщение из топика Kafka и сверяет его содержимое (`id`, `item_name`, `quantity`).

Ожидаемый результат:
```
tests/test_order_flow.py::test_order_creation_and_notification_flow PASSED
```

### 5. Что проверяет тест
- С помощью `OrderFactory.create_batch(3)` создаются 3 заказа и сохраняются в тестовую БД.
- С помощью `OrderFactory.build()` формируется ещё один заказ и передаётся в `process_order` (сервис `orders`).
- `process_order` сохраняет заказ в PostgreSQL и публикует событие в Kafka.
- Тест проверяет, что запись появилась в БД с корректными полями.
- Вызывается `consume_and_notify` (сервис `notifications`), которое читает сообщение из топика Kafka.
- Тест проверяет, что сообщение содержит `id` и `item_name` отправленного заказа, а также что сервис `notifications` залогировал событие.

Все тестовые сущности генерируются `factory-boy` (через `Faker`); хардкода заказов в тесте нет. Внешние сервисы не используются — всё разворачивается в Docker-контейнерах через Testcontainers.

## Ограничения / примечания
- При первом запуске Testcontainers скачивает образы `postgres:16-alpine` и `confluentinc/cp-kafka:7.6.1` (может занять несколько минут).
- Тест использует `docker` через named pipe Docker Desktop; на Windows подключение к Kafka приводится к IPv4 `127.0.0.1`, так как Docker Desktop не пробрасывает порты на IPv6 `::1`.
- Весь запуск теста занимает около 1,5–2 минуты (старт контейнеров + инициализация брокеров).

## Исключаемые из коммита файлы
См. `.gitignore`: `__pycache__`, `.venv`, `.pytest_cache`, `*.egg-info`, `.idea/`, `.vscode/`, `*.egg`, `*.whl`, `.DS_Store` и т.п.
