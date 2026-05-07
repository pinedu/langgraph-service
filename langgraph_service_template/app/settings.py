from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_env: str = "dev"
    app_host: str = "0.0.0.0"
    app_port: int = 8090
    log_level: str = "INFO"
    log_dir: str = "logs"
    log_app_file_name: str = "app.log"
    log_access_file_name: str = "access.log"
    log_file_backup_count: int = 30
    log_include_request_fields: bool = True
    log_payload_preview_chars: int = 240

    llm_default_provider: str = "openai"
    llm_provider_router: str | None = None
    llm_provider_assistant: str | None = None

    openai_api_key: str = ""
    openai_base_url: str | None = ""
    openai_model_router: str = "gpt-4.1-mini"
    openai_model_assistant: str = "gpt-4.1-mini"
    openai_temperature_router: float = 0.1
    openai_temperature_assistant: float = 0.4

    kimi_base_url: str = "https://api.moonshot.cn/v1"
    kimi_api_key: str = ""
    kimi_model_router: str = "kimi-k2-0711-preview"
    kimi_model_assistant: str = "kimi-k2-0711-preview"

    faker_model_base_url: str = "https://faker-model.rhzy.ai/v1"
    faker_model_api_key: str = ""
    faker_model_router: str = "vllm/google/gemma-4-26B-A4B-it"
    faker_model_assistant: str = "vllm/google/gemma-4-26B-A4B-it"

    minimax_base_url: str = "https://api.minimaxi.com/v1"
    minimax_api_key: str = ""
    minimax_model_router: str = "MiniMax-M2.7"
    minimax_model_assistant: str = "MiniMax-M2.7"

    langgraph_checkpointer: str = "memory"
    langgraph_checkpointer_auto_setup: bool = False
    langgraph_thread_ttl_hours: int = 168
    langgraph_memory_max_tokens: int = 1200
    langgraph_memory_summary_chars: int = 1200
    heavy_payload_ttl_seconds: int = 86400
    heavy_payload_enable_postgres: bool = True
    heavy_payload_prune_batch_size: int = 500

    postgres_dsn: str = Field(
        default="postgresql+psycopg://user:password@127.0.0.1:5432/template_db"
    )
    redis_url: str | None = None

    ocr_base_url: str = "https://ocr.rhzy.ai"
    ocr_timeout_seconds: int = 600
    ocr_verify_ssl: bool = False
    ocr_backend: str = "vlm-auto-engine"
    ocr_lang_list: str = "ch"
    ocr_table_enable_pdf: bool = True
    ocr_table_enable_image: bool = False
    ocr_auto_rotate_pdf: bool = False
    ocr_auto_rotate_image: bool = True

    max_upload_files: int = 20
    max_upload_file_mb: int = 500
    max_image_file_mb: int = 10
    ocr_max_parallel: int = 5

    def resolve_provider(self, role: str) -> str:
        overrides = {
            "router": self.llm_provider_router,
            "assistant": self.llm_provider_assistant,
        }
        return (overrides.get(role) or self.llm_default_provider).strip().lower()

    def get_llm_config(self, role: str) -> dict[str, str]:
        provider = self.resolve_provider(role)
        if provider == "openai":
            return {
                "provider": provider,
                "api_key": self.openai_api_key,
                "base_url": self.openai_base_url,
                "model": getattr(self, f"openai_model_{role}"),
            }
        if provider == "kimi":
            return {
                "provider": provider,
                "api_key": self.kimi_api_key,
                "base_url": self.kimi_base_url,
                "model": getattr(self, f"kimi_model_{role}"),
            }
        if provider == "faker":
            return {
                "provider": provider,
                "api_key": self.faker_model_api_key,
                "base_url": self.faker_model_base_url,
                "model": getattr(self, f"faker_model_{role}"),
            }
        if provider == "minimax":
            return {
                "provider": provider,
                "api_key": self.minimax_api_key,
                "base_url": self.minimax_base_url,
                "model": getattr(self, f"minimax_model_{role}"),
            }
        raise ValueError(f"Unsupported llm provider: {provider}")

    @property
    def postgres_checkpointer_dsn(self) -> str:
        if self.postgres_dsn.startswith("postgresql+psycopg://"):
            return self.postgres_dsn.replace("postgresql+psycopg://", "postgresql://", 1)
        return self.postgres_dsn


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
