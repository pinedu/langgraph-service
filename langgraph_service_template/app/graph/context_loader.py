from .heavy_state import get_heavy_payload
from .state import TemplateGraphState


def resolve_aggregated_text(state: TemplateGraphState) -> str:
    aggregated_text = (state.get("aggregated_text") or "").strip()
    if aggregated_text:
        return aggregated_text
    heavy_payload = get_heavy_payload(state.get("aggregated_text_ref", ""))
    if isinstance(heavy_payload, dict):
        text = heavy_payload.get("text")
        if isinstance(text, str):
            return text
    return ""


def resolve_final_answer(state: TemplateGraphState) -> str:
    final_answer = (state.get("final_answer") or "").strip()
    if final_answer:
        return final_answer
    heavy_payload = get_heavy_payload(state.get("answer_ref", ""))
    if isinstance(heavy_payload, dict):
        text = heavy_payload.get("text")
        if isinstance(text, str):
            return text
    return ""
