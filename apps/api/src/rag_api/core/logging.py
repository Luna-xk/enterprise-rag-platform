import json
import logging
import re
import sys
from datetime import UTC, datetime
from typing import TextIO

REDACTED = "[REDACTED]"
_SENSITIVE_KEYS = {
    "authorization",
    "cookie",
    "password",
    "token",
    "tokenvalue",
    "apikey",
}
_STANDARD_LOG_RECORD_KEYS = set(logging.makeLogRecord({}).__dict__)
_SENSITIVE_TEXT_PATTERN = re.compile(
    r"(?P<label>\b(?:authorization|cookie|pass[\s_-]*word|"
    r"token(?:[\s_-]*value)?|api[\s_-]*key)\b\s*[:=]\s*)"
    r"(?P<value>[^,;\n]+)",
    flags=re.IGNORECASE,
)


def _normalize_key(key: str) -> str:
    return "".join(character for character in key.lower() if character.isalnum())


def _redact_text(value: str) -> str:
    return _SENSITIVE_TEXT_PATTERN.sub(
        lambda match: f"{match.group('label')}{REDACTED}", value
    )


def _redact_value(value: object) -> object:
    if isinstance(value, dict):
        return {
            key: REDACTED
            if _normalize_key(str(key)) in _SENSITIVE_KEYS
            else _redact_value(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redact_value(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_redact_value(item) for item in value)
    if isinstance(value, str):
        return _redact_text(value)
    return value


class SensitiveDataFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = _redact_text(record.getMessage())
        record.args = ()
        for key in tuple(record.__dict__):
            if _normalize_key(key) in _SENSITIVE_KEYS:
                setattr(record, key, REDACTED)
            else:
                setattr(record, key, _redact_value(getattr(record, key)))
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "message": record.getMessage(),
        }
        payload.update(
            {
                key: value
                for key, value in record.__dict__.items()
                if key not in _STANDARD_LOG_RECORD_KEYS
            }
        )
        return json.dumps(payload, default=str)


def configure_logging(
    stream: TextIO | None = None, *, force: bool = False
) -> logging.Logger:
    logger = logging.getLogger("rag_api.access")
    logger.setLevel(logging.INFO)
    logger.propagate = False

    if force:
        logger.handlers.clear()
    if not logger.handlers:
        handler = logging.StreamHandler(stream or sys.stdout)
        handler.addFilter(SensitiveDataFilter())
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)

    return logger
