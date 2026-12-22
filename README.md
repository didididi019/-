# Чат-бот поддержки «ТехноВолна» (API)

Учебный проект: FastAPI + SQLAlchemy + Alembic + JWT.

## Установка
    python -m venv venv
    venv\Scripts\activate        (Windows)  |  source venv/bin/activate  (Linux/Mac)
    pip install -r requirements.txt

## Миграции и запуск
    alembic upgrade head
    uvicorn app.main:app --reload

Swagger UI: http://127.0.0.1:8000/docs

## Примеры запросов
    curl -X POST http://127.0.0.1:8000/auth/register -H "Content-Type: application/json" -d "{\"email\":\"user@mail.ru\",\"password\":\"123456\"}"
    curl -X POST http://127.0.0.1:8000/auth/login -H "Content-Type: application/json" -d "{\"email\":\"user@mail.ru\",\"password\":\"123456\"}"
    curl -X POST http://127.0.0.1:8000/chat/session -H "Authorization: Bearer <ТОКЕН>"
    curl -X POST http://127.0.0.1:8000/chat/message -H "Content-Type: application/json" -H "Authorization: Bearer <ТОКЕН>" -d "{\"session_id\":1,\"text\":\"Где мой заказ?\"}"
    curl http://127.0.0.1:8000/chat/history/1 -H "Authorization: Bearer <ТОКЕН>"

## Тесты
    pytest tests/ -v
