from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..bot import get_bot_reply
from ..database import get_db
from ..deps import get_current_user, get_owned_session
from ..models import ChatSession, Message, User
from ..schemas import HistoryOut, MessageIn, MessageOut, SessionOut
from ..security import decode_token

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("/session", response_model=SessionOut, status_code=status.HTTP_201_CREATED)
async def create_session(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> ChatSession:
    chat_session = ChatSession(user_id=user.id)
    db.add(chat_session)
    await db.commit()
    await db.refresh(chat_session)
    return chat_session


@router.post("/message", response_model=MessageOut)
async def send_message(
    session_id: int,
    body: MessageIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageOut:
    chat_session = await db.get(ChatSession, session_id)
    if chat_session is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Сессия не найдена")  
    if chat_session.user_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Нет доступа к этой сессии") 
    reply = get_bot_reply(body.text)
    user_msg = Message(session_id=chat_session.id, sender="user", text=body.text)
    bot_msg = Message(session_id=chat_session.id, sender="bot", text=reply)
    db.add_all([user_msg, bot_msg])
    await db.commit()
    await db.refresh(bot_msg)
    return MessageOut.model_validate(bot_msg)


@router.get("/history/{session_id}", response_model=HistoryOut)
async def get_history(
    chat_session: ChatSession = Depends(get_owned_session),
    db: AsyncSession = Depends(get_db),
) -> HistoryOut:
    result = await db.scalars(
        select(Message).where(Message.session_id == chat_session.id).order_by(Message.id)
    )
    return HistoryOut(session_id=chat_session.id, messages=list(result))


@router.websocket("/ws/chat")
async def ws_chat(ws: WebSocket, db: AsyncSession = Depends(get_db)) -> None:
    user_id = decode_token(ws.query_params.get("token", ""))
    if user_id is None:
        await ws.close(code=4401)
        return
    user = await db.get(User, user_id)
    if user is None:
        await ws.close(code=4401)
        return
    await ws.accept()

    chat_session = ChatSession(user_id=user.id)
    db.add(chat_session)
    await db.commit()
    await db.refresh(chat_session)
    await ws.send_json({"type": "session", "session_id": chat_session.id})

    while True:
        try:
            data = await ws.receive_json()
        except WebSocketDisconnect:
            break
        text = str(data.get("text", "")).strip()
        if not text:
            await ws.send_json({"type": "error", "detail": "Пустое сообщение"})
            continue
        reply = get_bot_reply(text)
        db.add_all([
            Message(session_id=chat_session.id, sender="user", text=text),
            Message(session_id=chat_session.id, sender="bot", text=reply),
        ])
        await db.commit()
        await ws.send_json({"type": "reply", "text": reply})