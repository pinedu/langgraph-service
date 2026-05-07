from langchain_openai import ChatOpenAI

from ..settings import get_settings


def _normalize_temperature(provider: str, base_url: str | None, temperature: float) -> float:
    normalized = max(temperature, 0.0)
    if provider == "minimax" and base_url and "minimaxi.com" in base_url and normalized <= 0:
        return 0.01
    return normalized


def _build_chat_model(role: str, temperature: float) -> ChatOpenAI:
    settings = get_settings()
    config = settings.get_llm_config(role)
    kwargs = {}
    if config["provider"] == "minimax" and config["base_url"] and "minimaxi.com" in config["base_url"]:
        kwargs["extra_body"] = {"reasoning_split": True}
    return ChatOpenAI(
        api_key=config["api_key"],
        base_url=config["base_url"],
        model=config["model"],
        temperature=_normalize_temperature(config["provider"], config["base_url"], temperature),
        **kwargs,
    )


def build_router_llm() -> ChatOpenAI:
    settings = get_settings()
    return _build_chat_model("router", settings.openai_temperature_router)


def build_assistant_llm() -> ChatOpenAI:
    settings = get_settings()
    return _build_chat_model("assistant", settings.openai_temperature_assistant)
