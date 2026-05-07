from langgraph.graph import END, START, StateGraph

from .checkpointer import get_checkpointer
from .nodes.finalize_answer import finalize_answer
from .nodes.ingest_files import should_ingest_files, summarize_ingest_result
from .nodes.memory import hydrate_memory_context, persist_conversation_memory
from .nodes.normalize_input import normalize_input
from .nodes.respond import respond
from .nodes.route_intent import classify_intent, intent_edge
from .state import TemplateGraphState
from ..subgraphs.ingest_graph import build_ingest_graph


def build_graph():
    graph = StateGraph(TemplateGraphState)
    graph.add_node("normalize_input", normalize_input)
    graph.add_node("hydrate_memory_context", hydrate_memory_context)
    graph.add_node("ingest_graph", build_ingest_graph())
    graph.add_node("summarize_ingest_result", summarize_ingest_result)
    graph.add_node("classify_intent", classify_intent)
    graph.add_node("respond", respond)
    graph.add_node("finalize_answer", finalize_answer)
    graph.add_node("persist_conversation_memory", persist_conversation_memory)

    graph.add_edge(START, "normalize_input")
    graph.add_edge("normalize_input", "hydrate_memory_context")
    graph.add_conditional_edges(
        "hydrate_memory_context",
        should_ingest_files,
        {"ingest": "ingest_graph", "skip": "classify_intent"},
    )
    graph.add_edge("ingest_graph", "summarize_ingest_result")
    graph.add_edge("summarize_ingest_result", "classify_intent")
    graph.add_conditional_edges(
        "classify_intent",
        intent_edge,
        {"respond": "respond", "agent": "respond"},
    )
    graph.add_edge("respond", "finalize_answer")
    graph.add_edge("finalize_answer", "persist_conversation_memory")
    graph.add_edge("persist_conversation_memory", END)
    return graph.compile(checkpointer=get_checkpointer())
