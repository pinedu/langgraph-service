from ..context_loader import resolve_final_answer
from ..state import TemplateGraphState


def finalize_answer(state: TemplateGraphState) -> TemplateGraphState:
    final_answer = resolve_final_answer(state).strip()
    if final_answer:
        return {"final_answer": ""}
    return {"final_answer": state.get("agent_output", "")}
