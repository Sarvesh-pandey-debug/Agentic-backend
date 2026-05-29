"""Phase 4 — Telegram Bot Service"""
import httpx
from app.core.config import settings


class TelegramService:
    @staticmethod
    def _url(method: str) -> str:
        return f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}/{method}"

    @staticmethod
    async def send_message(chat_id: int | str, text: str) -> dict:
        if not settings.TELEGRAM_BOT_TOKEN:
            raise ValueError("TELEGRAM_BOT_TOKEN is not configured in .env")
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.post(TelegramService._url("sendMessage"),
                                  json={"chat_id": chat_id, "text": text, "parse_mode": "Markdown"})
            r.raise_for_status()
            return r.json()

    @staticmethod
    async def set_webhook(webhook_url: str) -> dict:
        if not settings.TELEGRAM_BOT_TOKEN:
            raise ValueError("TELEGRAM_BOT_TOKEN is not configured in .env")
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.post(TelegramService._url("setWebhook"), json={"url": webhook_url})
            r.raise_for_status()
            return r.json()

    @staticmethod
    async def get_webhook_info() -> dict:
        if not settings.TELEGRAM_BOT_TOKEN:
            return {"ok": False, "description": "Bot token not configured"}
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.get(TelegramService._url("getWebhookInfo"))
            return r.json()
