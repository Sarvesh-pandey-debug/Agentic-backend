"""Phase 4 — Telegram Messaging Gateway"""
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.database import get_db
from app.models.agent import Agent, AgentStatus
from app.models.message import Message, MessageChannel, MessageRole
from app.services.agent_runtime import AgentRuntime
from app.services.telegram_service import TelegramService

router = APIRouter(prefix="/messaging", tags=["Messaging"])


@router.post("/telegram/webhook", summary="Receive Telegram messages")
async def telegram_webhook(request: Request, db: AsyncSession = Depends(get_db)):
    body = await request.json()
    msg = body.get("message") or body.get("edited_message")
    if not msg:
        return {"ok": True}

    chat_id: int = msg.get("chat", {}).get("id")
    text: str = msg.get("text", "").strip()
    if not text or not chat_id:
        return {"ok": True}

    result = await db.execute(select(Agent).where(Agent.status == AgentStatus.active))
    all_active = result.scalars().all()
    agent = next(
        (a for a in all_active if "telegram" in (a.channels or [])),
        all_active[0] if all_active else None,
    )

    if not agent:
        await TelegramService.send_message(chat_id, "No active agents available.")
        return {"ok": True}

    session_id = f"tg-{chat_id}"
    try:
        run_result = await AgentRuntime.run(agent, text)
        reply, tokens = run_result["content"], run_result["tokens_used"]
    except Exception as exc:
        reply, tokens = f"Agent error: {exc}", 0

    now = datetime.utcnow()
    db.add(Message(id=str(uuid.uuid4()), agent_id=agent.id, role=MessageRole.user,
                   content=text, channel=MessageChannel.telegram, session_id=session_id,
                   tokens_used=0, created_at=now))
    db.add(Message(id=str(uuid.uuid4()), agent_id=agent.id, role=MessageRole.agent,
                   content=reply, channel=MessageChannel.telegram, session_id=session_id,
                   tokens_used=tokens, created_at=now))
    await db.flush()

    try:
        await TelegramService.send_message(chat_id, reply)
    except Exception:
        pass

    return {"ok": True}


@router.post("/telegram/set-webhook", summary="Register webhook with Telegram")
async def set_webhook():
    if not settings.TELEGRAM_WEBHOOK_URL:
        raise HTTPException(status_code=400, detail="TELEGRAM_WEBHOOK_URL not set in .env")
    return await TelegramService.set_webhook(settings.TELEGRAM_WEBHOOK_URL)


@router.get("/telegram/webhook-info", summary="Get current webhook info from Telegram")
async def get_webhook_info():
    return await TelegramService.get_webhook_info()
