"""
route_intent
============
在原有 respond / agent 路由基础上增加 report 分支。
判断逻辑（按优先级）：
  1. state 中已有 risk_result（规则引擎已执行）且 query 为空或含报告触发词 → report
  2. 原有关键词 → agent
  3. 否则走 LLM 路由器；LLM 不可用时默认 respond
"""

from __future__ import annotations

from ...settings import get_settings
from ..llm import build_router_llm
from ..prompting import load_prompt
from ..schemas import IntentRouteModel
from ..state import TemplateGraphState


# 直接触发报告生成的关键词
_REPORT_TRIGGERS = ("生成报告", "出报告", "报告", "分析报告", "风险报告", "薪莫愁")
# 直接触发 agent 的关键词（原有）
_AGENT_TRIGGERS  = ("继续", "详细", "展开", "查一下", "tool", "agent")


def classify_intent(state: TemplateGraphState) -> TemplateGraphState:
    query       = (state.get("query") or "").strip()
    risk_result = state.get("risk_result") or {}

    # ── 规则 1：规则引擎已产出结果，且 query 为空或含报告触发词 ──────────────
    if risk_result:
        if not query or any(kw in query for kw in _REPORT_TRIGGERS):
            return {"intent": "report"}

    # ── 规则 2：强制 agent 路由 ────────────────────────────────────────────────
    if any(kw in query for kw in _AGENT_TRIGGERS):
        return {"intent": "agent"}

    # ── 规则 3：含报告触发词（即使 risk_result 还没跑完） ─────────────────────
    if any(kw in query for kw in _REPORT_TRIGGERS):
        return {"intent": "report"}

    # ── 规则 4：LLM 路由器（复用原有逻辑） ────────────────────────────────────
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
