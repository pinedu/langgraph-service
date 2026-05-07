from langchain_core.messages import HumanMessage, SystemMessage

from ...settings import get_settings
from ..context_loader import resolve_aggregated_text
from ..heavy_state import put_heavy_payload
from ..llm import build_assistant_llm
from ..prompting import load_prompt
from ..state import TemplateGraphState


def respond(state: TemplateGraphState) -> TemplateGraphState:
    query = (state.get("query") or "").strip() or "Summarize the uploaded materials."
    memory_context = (state.get("memory_context") or "").strip()
    aggregated_text = resolve_aggregated_text(state).strip()

    settings = get_settings()
    if settings.get_llm_config("assistant")["api_key"]:
        try:
            llm = build_assistant_llm()
            response = llm.invoke(
                [
                    SystemMessage(content=load_prompt("assistant.txt")),
                    HumanMessage(
                        content=(
                            f"User query:\n{query}\n\n"
                            f"Memory context:\n{memory_context or 'None'}\n\n"
                            f"Aggregated materials:\n{aggregated_text or 'None'}"
                        )
                    ),
                ]
            )
            answer = str(response.content).strip()
            return {
                "answer_ref": put_heavy_payload("answer", {"text": answer}),
                "answer_summary": answer[:240],
                "final_answer": "",
            }
        except Exception:
            pass

    placeholder = (
        f"Template response placeholder.\n\nQuery: {query}\n\n"
        f"Memory: {memory_context[:240] or 'None'}\n\n"
        f"Materials: {aggregated_text[:400] or 'None'}"
    )
    return {
        "answer_ref": put_heavy_payload("answer", {"text": placeholder}),
        "answer_summary": placeholder[:240],
        "final_answer": "",
    }
