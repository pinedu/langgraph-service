import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from .api.routes_chat import router as chat_router
from .api.routes_files import router as files_router
from .api.routes_report import router as report_router
from .logging_utils import configure_logging
from .middleware import RequestLoggingMiddleware
from .settings import get_settings


configure_logging()
LOGGER = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    LOGGER.info(
        "app_started env=%s host=%s port=%s log_level=%s",
        settings.app_env,
        settings.app_host,
        settings.app_port,
        settings.log_level,
    )
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="薪莫愁 · 农民工工资合规分析系统",
        version="1.0.0",
        debug=settings.app_env == "dev",
        lifespan=lifespan,
    )
    app.add_middleware(RequestLoggingMiddleware)
    app.include_router(chat_router)
    app.include_router(files_router)
    app.include_router(report_router)   # 薪莫愁专用端点
    return app


app = create_app()
