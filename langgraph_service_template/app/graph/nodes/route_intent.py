from ...settings import get_settings
from ..llm import build_router_llm
from ..prompting import load_prompt
from ..schemas import IntentRouteModel
from ..state import TemplateGraphState


def classify_intent(state: TemplateGraphState) -> TemplateGraphState:
    query = (state.get("query") or "").strip()
    if any(keyword in query for keyword in ("继续", "详细", "展开", "查一下", "tool", "agent")):
        return {"intent": "agent"}

    settings = get_settings()
    if settings.get_llm_config("router")["api_key"]:
        try:
            llm = build_router_llm().with_structured_output(IntentRouteModel)
            result = llm.invoke(
                f"{load_prompt('router.txt')}\n\nUser query:\n{query or 'Please summarize the uploaded materials.'}"
            )
            return {"intent": result.intent}
        except Exception:
            pass
    return {"intent": "respond"}


def intent_edge(state: TemplateGraphState) -> str:
    return state.get("intent", "respond")
