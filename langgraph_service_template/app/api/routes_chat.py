from __future__ import annotations

import json
import logging
from typing import Any, AsyncIterator

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from ..graph.context_loader import resolve_final_answer
from ..graph.main import build_graph
from ..graph.state import FileItem
from ..logging_utils import build_request_logger, preview_text


router = APIRouter(prefix="/chat", tags=["chat"])
graph = build_graph()
LOGGER = logging.getLogger(__name__)


class ChatRequest(BaseModel):
    thread_id: str
    query: str = ""
    uploaded_files: list[FileItem] = Field(default_factory=list)
    stream: bool = False


@router.post("/invoke")
async def invoke_chat(payload: ChatRequest, request: Request):
    request_id = getattr(request.state, "request_id", "-")
    logger = build_request_logger(__name__, request_id=request_id, thread_id=payload.thread_id)
    wants_stream = payload.stream or "text/event-stream" in request.headers.get("accept", "")
    logger.info(
        "chat_invoke_received stream=%s uploaded_file_count=%s query_preview=%s",
        wants_stream,
        len(payload.uploaded_files),
        preview_text(payload.query),
    )
    if wants_stream:
        return StreamingResponse(
            _stream_chat_events(payload, logger),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"},
        )
    result = _run_graph_with_logging(payload.model_dump(exclude={"stream"}), payload.thread_id, logger)
    logger.info("chat_invoke_completed answer_chars=%s", len(resolve_final_answer(result) or ""))
    return _build_final_response(payload, result)


async def _stream_chat_events(payload: ChatRequest, logger: logging.LoggerAdapter) -> AsyncIterator[str]:
    latest_state: dict[str, Any] = payload.model_dump(exclude={"stream"})
    yield _sse_event(
        "start",
        {
            "thread_id": payload.thread_id,
            "query": payload.query,
            "uploaded_file_count": len(payload.uploaded_files),
        },
    )
    try:
        async for mode, chunk in graph.astream(
            payload.model_dump(exclude={"stream"}),
            config={"configurable": {"thread_id": payload.thread_id}},
            stream_mode=["updates", "values"],
        ):
            if mode == "values" and isinstance(chunk, dict):
                latest_state = chunk
                continue
            if mode != "updates" or not isinstance(chunk, dict):
                continue
            node_name, node_payload = next(iter(chunk.items()))
            logger.info("chat_stream_node node=%s", node_name)
            yield _sse_event(
                "node",
                {"node": node_name, "payload": _dehydrate_node_payload(node_payload)},
            )
        yield _sse_event("final", _build_final_response(payload, latest_state))
        yield _sse_event("done", {"thread_id": payload.thread_id})
    except Exception as exc:
        logger.exception("chat_stream_failed error=%s", exc)
        yield _sse_event("error", {"thread_id": payload.thread_id, "message": str(exc)})


def _run_graph_with_logging(payload: dict[str, Any], thread_id: str, logger: logging.LoggerAdapter) -> dict[str, Any]:
    latest_state: dict[str, Any] = payload
    for mode, chunk in graph.stream(
        payload,
        config={"configurable": {"thread_id": thread_id}},
        stream_mode=["updates", "values"],
    ):
        if mode == "values" and isinstance(chunk, dict):
            latest_state = chunk
            continue
        if mode != "updates" or not isinstance(chunk, dict):
            continue
        node_name, _ = next(iter(chunk.items()))
        logger.info("chat_graph_node node=%s", node_name)
    return latest_state


def _build_final_response(payload: ChatRequest, result: dict[str, Any]) -> dict[str, Any]:
    return {
        "thread_id": payload.thread_id,
        "final_answer": resolve_final_answer(result) or result.get("final_answer", ""),
        "memory_context": result.get("memory_context", ""),
        "intent": result.get("intent", ""),
        "file_summary": result.get("file_summary", ""),
    }


def _dehydrate_node_payload(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {"value": str(payload)}
    compact: dict[str, Any] = {}
    for key in ("intent", "memory_context", "file_summary", "aggregated_text_summary", "answer_summary"):
        value = payload.get(key)
        if isinstance(value, str) and value:
            compact[key] = value[:240]
    return compact


def _sse_event(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
