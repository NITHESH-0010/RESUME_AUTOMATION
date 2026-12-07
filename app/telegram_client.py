"""
Sends an admin-side Telegram notification when a resume is generated
(not the candidate's own Telegram — the form doesn't collect one).
Get a bot token from @BotFather and your chat ID from @userinfobot.
"""
import logging

import httpx

from app.config import settings
from app.log_safety import redact_secrets

logger = logging.getLogger("resume_automation.telegram")


class TelegramError(RuntimeError):
    pass


async def notify_admin(data: dict, message: str | None = None) -> None:
    if not settings.telegram_bot_token or not settings.telegram_chat_id:
        logger.warning("Telegram not configured — skipping admin notification.")
        return

    if message:
        text = (
            "\u26a0\ufe0f Resume generation alert\n"
            f"{message}\n"
            f"Submission ID: {data['submission_id']}"
        )
    else:
        text = (
            "\U0001F4C4 New resume generated\n"
            f"Name: {data['full_name']}\n"
            f"Email: {data['email']}\n"
            f"Submission ID: {data['submission_id']}"
        )
    url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"

    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            response = await client.post(
                url, json={"chat_id": settings.telegram_chat_id, "text": text}
            )
        except httpx.HTTPError as exc:
            raise TelegramError(
                f"Telegram request failed ({type(exc).__name__})."
            ) from None
        if response.status_code >= 400:
            safe_detail = redact_secrets(response.text[:300])
            raise TelegramError(
                f"Telegram error {response.status_code}: {safe_detail}"
            )
