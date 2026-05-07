"""
main.py — 薪莫愁改造版主图
===========================
改动点（相对模板）：
  1. normalize_input 之后立即执行 rule_engine_node（纯 Python 计算，无 IO）
  2. intent_edge 新增 "report" 分支 → report_node
  3. report_node 与 respond 均汇入 finalize_answer

原有节点（hydrate_memory_context / ingest_graph / persist_conversation_memory 等）
全部复用，不做任何改动。
"""

from langgraph.graph import END, START, StateGraph

from .checkpointer import get_checkpointer
from .nodes.finalize_answer import finalize_answer
from .nodes.ingest_files import should_ingest_files, summarize_ingest_result
from .nodes.memory import hydrate_memory_context, persist_conversation_memory
from .nodes.normalize_input import normalize_input
from .nodes.report import generate_report
from .nodes.respond import respond
from .nodes.route_intent import classify_intent, intent_edge
from .nodes.rule_engine import run_rule_engine
from .state import TemplateGraphState
from ..subgraphs.ingest_graph import build_ingest_graph


def build_graph():
    graph = StateGraph(TemplateGraphState)

    # ── 原有节点（全部复用） ──────────────────────────────────────────────────
    graph.add_node("normalize_input",             normalize_input)
    graph.add_node("hydrate_memory_context",      hydrate_memory_context)
    graph.add_node("ingest_graph",                build_ingest_graph())
    graph.add_node("summarize_ingest_result",     summarize_ingest_result)
    graph.add_node("classify_intent",             classify_intent)
    graph.add_node("respond",                     respond)
    graph.add_node("finalize_answer",             finalize_answer)
    graph.add_node("persist_conversation_memory", persist_conversation_memory)

    # ── 新增节点 ──────────────────────────────────────────────────────────────
    graph.add_node("rule_engine_node",            run_rule_engine)
    graph.add_node("report_node",                 generate_report)

    # ── 边 ───────────────────────────────────────────────────────────────────
    graph.add_edge(START, "normalize_input")

    # normalize_input → rule_engine_node（纯计算，立即执行，无 IO）
    graph.add_edge("normalize_input", "rule_engine_node")

    # rule_engine_node → hydrate_memory_context（接回原有链路）
    graph.add_edge("rule_engine_node", "hydrate_memory_context")

    # 按需进入 ingest_graph
    graph.add_conditional_edges(
        "hydrate_memory_context",
        should_ingest_files,
        {"ingest": "ingest_graph", "skip": "classify_intent"},
    )
    graph.add_edge("ingest_graph",             "summarize_ingest_result")
    graph.add_edge("summarize_ingest_result",  "classify_intent")

    # 路由：新增 report 分支
    graph.add_conditional_edges(
        "classify_intent",
        intent_edge,
        {
            "respond": "respond",
            "agent":   "respond",      # agent 暂时也走 respond，后续可扩展
            "report":  "report_node",
        },
    )

    # report_node 和 respond 均汇入 finalize_answer
    graph.add_edge("report_node",  "finalize_answer")
    graph.add_edge("respond",      "finalize_answer")

    graph.add_edge("finalize_answer",             "persist_conversation_memory")
    graph.add_edge("persist_conversation_memory", END)

    return graph.compile(checkpointer=get_checkpointer())
