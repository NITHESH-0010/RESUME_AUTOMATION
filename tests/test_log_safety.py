import asyncio
import logging
from types import SimpleNamespace

import httpx
import pytest

from app import main as app_main
from app import telegram_client
from app.log_safety import SecretRedactingFilter, configure_logging


def test_filter_redacts_telegram_token_in_message_and_args():
    flt = SecretRedactingFilter()
    fake_token = "bot123456:ABC-fake_token"

    record_msg = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg=f"POST https://api.telegram.org/{fake_token}/sendMessage",
        args=(),
        exc_info=None,
    )
    assert flt.filter(record_msg) is True
    assert fake_token not in record_msg.getMessage()
    assert "bot<redacted>" in record_msg.getMessage()

    record_args = logging.LogRecord(
        name="test",
        level=logging.ERROR,
        pathname=__file__,
        lineno=2,
        msg="Request %d failed for %s with %s",
        args=(
            500,
            f"https://api.telegram.org/{fake_token}/sendMessage",
            RuntimeError(f"boom {fake_token}"),
        ),
        exc_info=None,
    )
    assert flt.filter(record_args) is True
    rendered = record_args.getMessage()
    assert fake_token not in rendered
    assert "500" in rendered
    assert rendered.count("bot<redacted>") == 2


def test_filter_redacts_api_keys_and_authorization_headers():
    flt = SecretRedactingFilter()
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg=(
            "headers={'api-key': 'brevo-secret', 'x-goog-api-key': 'gemini-secret'} "
            "Authorization: Bearer jwt-secret"
        ),
        args=(),
        exc_info=None,
    )
    flt.filter(record)
    rendered = record.getMessage()
    assert "brevo-secret" not in rendered
    assert "gemini-secret" not in rendered
    assert "jwt-secret" not in rendered
    assert rendered.count("<redacted>") == 3


def test_configure_logging_silences_httpx_and_attaches_filter_to_root_and_uvicorn():
    root_handler = logging.StreamHandler()
    uvicorn_logger = logging.getLogger("uvicorn.error")
    uvicorn_handler = logging.StreamHandler()
    logging.getLogger().addHandler(root_handler)
    uvicorn_logger.addHandler(uvicorn_handler)
    try:
        configure_logging()
        assert logging.getLogger("httpx").level == logging.WARNING
        assert logging.getLogger("httpcore").level == logging.WARNING
        assert any(
            isinstance(f, SecretRedactingFilter) for f in root_handler.filters
        )
        assert any(
            isinstance(f, SecretRedactingFilter) for f in uvicorn_handler.filters
        )
        assert app_main.app is not None
    finally:
        logging.getLogger().removeHandler(root_handler)
        uvicorn_logger.removeHandler(uvicorn_handler)


def test_telegram_errors_never_contain_token_or_full_url(monkeypatch):
    fake_token = "123456:ABC-fake_token"
    monkeypatch.setattr(
        telegram_client,
        "settings",
        SimpleNamespace(telegram_bot_token=fake_token, telegram_chat_id="999"),
    )

    class FailingClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, *, json):
            raise httpx.ConnectError(
                f"Failed connecting to {url}",
                request=httpx.Request("POST", url),
            )

    monkeypatch.setattr(
        telegram_client.httpx, "AsyncClient", lambda timeout: FailingClient()
    )

    with pytest.raises(telegram_client.TelegramError) as exc_info:
        asyncio.run(
            telegram_client.notify_admin(
                {
                    "submission_id": "sub-1",
                    "full_name": "Ada",
                    "email": "ada@example.com",
                }
            )
        )
    message = str(exc_info.value)
    assert fake_token not in message
    assert "api.telegram.org" not in message

    class ErrorStatusClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, *, json):
            return SimpleNamespace(
                status_code=401,
                text=f"Unauthorized for https://api.telegram.org/bot{fake_token}/sendMessage",
            )

    monkeypatch.setattr(
        telegram_client.httpx, "AsyncClient", lambda timeout: ErrorStatusClient()
    )

    with pytest.raises(telegram_client.TelegramError) as status_exc:
        asyncio.run(
            telegram_client.notify_admin(
                {
                    "submission_id": "sub-2",
                    "full_name": "Ada",
                    "email": "ada@example.com",
                }
            )
        )
    status_message = str(status_exc.value)
    assert fake_token not in status_message
    assert "bot<redacted>" in status_message
