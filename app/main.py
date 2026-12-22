import logging

from fastapi import Depends, FastAPI, Header, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session as DBSession

from app import bot, models, schemas, security
from app.database import get_db

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("chatbot")

app = FastAPI(title="ТехноВолна — API чат-бота поддержки", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # для продакшена перечислить конкретные домены
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    logger.info("Запрос: %s %s", request.method, request.url.path)
    response = await call_next(request)
    logger.info("Ответ: %s -> %s", request.url.path, response.status_code)
    return response


@app.exception_handler(HTTPException)
async def http_error_handler(request: Request, exc: HTTPException) -> JSONResponse:
    logger.warning("HTTP %s на %s: %s", exc.status_code, request.url.path, exc.detail)
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


async def get_optional_user(
    authorization: str | None = Header(default=None),
    db: DBSession = Depends(get_db),
) -> models.User | None:
    """Возвращает пользователя, если передан валидный токен, иначе None."""
    if not authorization or not authorization.startswith("Bearer "):
        return None
    user_id = security.decode_token(authorization.removeprefix("Bearer "))
    if user_id is None:
        return None
    return db.get(models.User, user_id)


async def get_current_user(
    authorization: str | None = Header(default=None),
    db: DBSession = Depends(get_db),
) -> models.User:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Требуется авторизация")
    user_id = security.decode_token(authorization.removeprefix("Bearer "))
    if user_id is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Невалидный или истёкший токен")
    user = db.get(models.User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Пользователь не найден")
    return user


@app.post("/auth/register", response_model=schemas.Token, status_code=201)
async def register(data: schemas.UserCreate, db: DBSession = Depends(get_db)) -> schemas.Token:
    existing = db.scalar(select(models.User).where(models.User.email == data.email))
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT, "Пользователь с таким email уже существует")
    user = models.User(email=data.email, hashed_password=security.hash_password(data.password))
    db.add(user)
    db.commit()
    db.refresh(user)
    logger.info("Зарегистрирован пользователь id=%s", user.id)
    return schemas.Token(access_token=security.create_access_token(user.id))


@app.post("/auth/login", response_model=schemas.Token)
async def login(data: schemas.UserLogin, db: DBSession = Depends(get_db)) -> schemas.Token:
    user = db.scalar(select(models.User).where(models.User.email == data.email))
    if user is None or not security.verify_password(data.password, user.hashed_password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Неверный email или пароль")
    return schemas.Token(access_token=security.create_access_token(user.id))


@app.post("/chat/session", response_model=schemas.SessionOut, status_code=201)
async def create_chat_session(
    db: DBSession = Depends(get_db),
    user: models.User | None = Depends(get_optional_user),
) -> models.Session:
    session_obj = models.Session(user_id=user.id if user else None)
    db.add(session_obj)
    db.commit()
    db.refresh(session_obj)
    logger.info("Создана сессия id=%s (user=%s)", session_obj.id, user.id if user else None)
    return session_obj


@app.post("/chat/message", response_model=schemas.MessageOut)
async def send_message(
    data: schemas.ChatMessageIn,
    db: DBSession = Depends(get_db),
    user: models.User | None = Depends(get_optional_user),
) -> models.Message:
    session_obj = db.get(models.Session, data.session_id)
    if session_obj is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Сессия не найдена")
    if user is not None and session_obj.user_id not in (None, user.id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Нет доступа к этой сессии")

    reply = bot.get_reply(data.text)

    db.add(models.Message(session_id=session_obj.id, sender="user", text=data.text))
    bot_message = models.Message(session_id=session_obj.id, sender="bot", text=reply)
    db.add(bot_message)
    db.commit()
    db.refresh(bot_message)
    return bot_message


@app.get("/chat/history/{session_id}", response_model=schemas.HistoryOut)
async def get_history(
    session_id: int,
    db: DBSession = Depends(get_db),
    user: models.User = Depends(get_current_user),
) -> schemas.HistoryOut:
    session_obj = db.get(models.Session, session_id)
    if session_obj is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Сессия не найдена")
    if session_obj.user_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Нет доступа к этой сессии")
    return schemas.HistoryOut(session_id=session_obj.id, messages=session_obj.messages)