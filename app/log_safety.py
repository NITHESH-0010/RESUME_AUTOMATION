"""Logging safety filter and setup to prevent secret leakage."""
import logging
import re

_TELEGRAM_BOT_TOKEN_RE = re.compile(r"bot\d+:[A-Za-z0-9_-]+")
_QUOTED_HEADER_SECRET_RE = re.compile(
    r"""(["']?(?:api-key|x-goog-api-key|authorization)["']?\s*[:=]\s*)(["'])([^"']+)\2""",
    re.IGNORECASE,
)
_UNQUOTED_HEADER_SECRET_RE = re.compile(
    r"""(\b(?:api-key|x-goog-api-key|authorization)\s*[:=]\s*)(?!["'])([^\r\n,;}\]]+)""",
    re.IGNORECASE,
)

_UVICORN_LOGGER_NAMES = ("uvicorn", "uvicorn.error", "uvicorn.access")


def redact_secrets(text: str) -> str:
    """Redact Telegram bot tokens and sensitive HTTP header values from text."""
    redacted = _TELEGRAM_BOT_TOKEN_RE.sub("bot<redacted>", text)
    redacted = _QUOTED_HEADER_SECRET_RE.sub(r"\1\2<redacted>\2", redacted)
    redacted = _UNQUOTED_HEADER_SECRET_RE.sub(r"\1<redacted>", redacted)
    return redacted


def _redact_value(value):
    if isinstance(value, str):
        return redact_secrets(value)
    if isinstance(value, BaseException):
        return redact_secrets(str(value))
    if isinstance(value, tuple):
        return tuple(_redact_value(item) for item in value)
    if isinstance(value, list):
        return [_redact_value(item) for item in value]
    if isinstance(value, dict):
        return {key: _redact_value(item) for key, item in value.items()}
    return value


class SecretRedactingFilter(logging.Filter):
    """Logging filter that scrubs secrets from record messages and args."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_secrets(record.msg)
        elif record.msg is not None:
            record.msg = redact_secrets(str(record.msg))

        if record.args is not None:
            record.args = _redact_value(record.args)

        if isinstance(record.exc_text, str):
            record.exc_text = redact_secrets(record.exc_text)

        return True


def _attach_filter_to_logger(logger_obj: logging.Logger, secret_filter: logging.Filter) -> None:
    for handler in logger_obj.handlers:
        if not any(isinstance(existing, SecretRedactingFilter) for existing in handler.filters):
            handler.addFilter(secret_filter)


def configure_logging() -> None:
    """Silence verbose HTTP client logs and attach SecretRedactingFilter."""
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)

    secret_filter = SecretRedactingFilter()
    _attach_filter_to_logger(logging.getLogger(), secret_filter)
    for logger_name in _UVICORN_LOGGER_NAMES:
        _attach_filter_to_logger(logging.getLogger(logger_name), secret_filter)
