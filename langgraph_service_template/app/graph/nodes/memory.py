from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, RemoveMessage, trim_messages
from langgraph.graph.message import REMOVE_ALL_MESSAGES

from ...settings import get_settings
from ..context_loader import resolve_final_answer
from ..state import TemplateGraphState


def _message_role(message: BaseMessage) -> str:
    if isinstance(message, HumanMessage):
        return "user"
    if isinstance(message, AIMessage):
        return "assistant"
    return "message"


def _message_line(message: BaseMessage) -> str:
    content = str(message.content).strip().replace("\n", " ")
    if len(content) > 160:
        content = f"{content[:160]}...(truncated)"
    return f"{_message_role(message)}: {content}"


def hydrate_memory_context(state: TemplateGraphState) -> TemplateGraphState:
    settings = get_settings()
    messages = state.get("messages") or []
    memory_summary = (state.get("memory_summary") or "").strip()
    if not messages:
        return {"memory_context": memory_summary}
    recent_messages = trim_messages(
        messages,
        max_tokens=settings.langgraph_memory_max_tokens,
        token_counter="approximate",
        strategy="last",
        start_on="human",
        end_on=("human", "ai"),
        allow_partial=False,
    )
    recent_text = "\n".join(_message_line(message) for message in recent_messages if str(message.content).strip())
    parts = []
    if memory_summary:
        parts.append(f"[history]\n{memory_summary}")
    if recent_text:
        parts.append(f"[recent]\n{recent_text}")
    return {"memory_context": "\n\n".join(parts)}


def persist_conversation_memory(state: TemplateGraphState) -> TemplateGraphState:
    query = (state.get("query") or "").strip()
    if not query:
        return {}
    settings = get_settings()
    existing_messages = list(state.get("messages") or [])
    existing_summary = (state.get("memory_summary") or "").strip()
    final_answer = resolve_final_answer(state).strip()
    new_messages = [
        HumanMessage(content=query),
        AIMessage(content=f"answer={final_answer[:160] or state.get('agent_output', '')[:160]}"),
    ]
    complete_messages = existing_messages + new_messages
    trimmed_messages = trim_messages(
        complete_messages,
        max_tokens=settings.langgraph_memory_max_tokens,
        token_counter="approximate",
        strategy="last",
        start_on="human",
        end_on=("human", "ai"),
        allow_partial=False,
    )
    dropped_messages = complete_messages[: max(0, len(complete_messages) - len(trimmed_messages))]
    new_lines = [_message_line(message) for message in dropped_messages if str(message.content).strip()]
    merged = "\n".join(part for part in (existing_summary, "\n".join(new_lines)) if part)
    if len(merged) > settings.langgraph_memory_summary_chars:
        merged = f"...{merged[-settings.langgraph_memory_summary_chars + 3:]}"
    return {
        "messages": [RemoveMessage(id=REMOVE_ALL_MESSAGES), *trimmed_messages],
        "memory_summary": merged,
    }
