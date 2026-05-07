from __future__ import annotations

import logging
import re
from logging.config import dictConfig
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path
from typing import Any
from uuid import uuid4

from .settings import get_settings


_LOGGING_CONFIGURED = False


class RequestContextFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "request_id"):
            record.request_id = "-"
        if not hasattr(record, "thread_id"):
            record.thread_id = "-"
        if not hasattr(record, "case_id"):
            record.case_id = "-"
        return True


class DailySuffixFileHandler(TimedRotatingFileHandler):
    def __init__(self, filename: str, backup_count: int, encoding: str = "utf-8") -> None:
        super().__init__(
            filename=filename,
            when="midnight",
            interval=1,
            backupCount=backup_count,
            encoding=encoding,
        )
        self.suffix = "%Y-%m-%d"
        self.extMatch = re.compile(r"^\d{4}-\d{2}-\d{2}(\.\w+)?$", re.ASCII)

    def rotation_filename(self, default_name: str) -> str:
        path = Path(default_name)
        parts = path.name.split(".")
        if len(parts) >= 3:
            stem = ".".join(parts[:-2])
            date_part = parts[-1]
            return str(path.with_name(f"{stem}.{date_part}.log"))
        return default_name

    def getFilesToDelete(self) -> list[str]:
        dir_name = Path(self.baseFilename).parent
        base_name = Path(self.baseFilename).name
        stem = base_name[:-4] if base_name.endswith(".log") else base_name
        pattern = re.compile(rf"^{re.escape(stem)}\.\d{{4}}-\d{{2}}-\d{{2}}\.log$")
        result = sorted(str(entry) for entry in dir_name.iterdir() if pattern.match(entry.name))
        if len(result) <= self.backupCount:
            return []
        return result[: len(result) - self.backupCount]


def configure_logging() -> None:
    global _LOGGING_CONFIGURED
    if _LOGGING_CONFIGURED:
        return

    settings = get_settings()
    log_dir = Path(settings.log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    formatter = (
        "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
        if not settings.log_include_request_fields
        else "%(asctime)s | %(levelname)s | %(name)s | %(message)s | "
        "request_id=%(request_id)s | thread_id=%(thread_id)s | case_id=%(case_id)s"
    )
    dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,
            "formatters": {"default": {"format": formatter, "datefmt": "%Y-%m-%d %H:%M:%S"}},
            "filters": {"request_context": {"()": RequestContextFilter}},
            "handlers": {
                "console": {
                    "class": "logging.StreamHandler",
                    "formatter": "default",
                    "filters": ["request_context"],
                },
                "app_file": {
                    "()": DailySuffixFileHandler,
                    "formatter": "default",
                    "filters": ["request_context"],
                    "filename": str(log_dir / settings.log_app_file_name),
                    "backup_count": settings.log_file_backup_count,
                    "encoding": "utf-8",
                },
                "access_file": {
                    "()": DailySuffixFileHandler,
                    "formatter": "default",
                    "filters": ["request_context"],
                    "filename": str(log_dir / settings.log_access_file_name),
                    "backup_count": settings.log_file_backup_count,
                    "encoding": "utf-8",
                },
            },
            "root": {"level": settings.log_level.upper(), "handlers": ["console", "app_file"]},
            "loggers": {
                "template.access": {
                    "level": settings.log_level.upper(),
                    "handlers": ["console", "access_file"],
                    "propagate": False,
                }
            },
        }
    )
    _LOGGING_CONFIGURED = True


def build_request_logger(
    name: str,
    *,
    request_id: str = "-",
    thread_id: str = "-",
    case_id: int | str = "-",
) -> logging.LoggerAdapter:
    return logging.LoggerAdapter(
        logging.getLogger(name),
        {"request_id": request_id, "thread_id": thread_id, "case_id": case_id},
    )


def make_request_id() -> str:
    return uuid4().hex[:12]


def preview_text(value: Any, max_chars: int | None = None) -> str:
    settings = get_settings()
    limit = max_chars or settings.log_payload_preview_chars
    text = str(value or "").replace("\n", " ").strip()
    if len(text) <= limit:
        return text
    return f"{text[:limit]}...(truncated)"
