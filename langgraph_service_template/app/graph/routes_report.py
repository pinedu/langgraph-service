"""
routes_report.py
================
薪莫愁专用 API 端点。

POST /report/submit
  接收完整业务 JSON（项目基本信息 + 资金 + 人员 + 工资册），
  直接触发 rule_engine + report_node，同步返回报告全文。

POST /report/stream
  同上，但以 SSE 流式返回，适合前端实时展示。
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from ..graph.context_loader import resolve_final_answer
from ..graph.main import build_graph
from ..logging_utils import build_request_logger, preview_text


router = APIRouter(prefix="/report", tags=["report"])
graph  = build_graph()
LOGGER = logging.getLogger(__name__)


# ── 请求体 ──────────────────────────────────────────────────────────────────
class ReportRequest(BaseModel):
    thread_id: str = Field(description="会话 ID，用于 checkpointer 持久化")
    project_meta: dict = Field(
        default_factory=dict,
        description="项目基本信息：项目名称、报告截止日期、合同约定拨付率阈值",
        example={
            "项目名称":        "XX 大桥工程",
            "报告截止日期":    "2025-06-30",
            "合同拨付率阈值":  0.85,
        },
    )
    finance_data: dict = Field(
        default_factory=dict,
        description="资金类数据",
        example={
            "当前进度产值":       5000000,
            "累计进度产值":       28000000,
            "本期拨付金额":       4250000,
            "累计拨付金额":       22000000,
            "本月专户发放金额":   380000,
            "累计发放金额":       20500000,
            "本期审定开始日期":   "2025-04-01",
            "本期审定结束日期":   "2025-06-30",
        },
    )
    personnel_data: dict = Field(
        default_factory=dict,
        description="人员类数据",
        example={
            "实名制系统总人数":                  120,
            "岗前教育及考勤发现未知人员数量":     22,
            "未知人员追踪至实名制数量":           15,
        },
    )
    salary_data: list = Field(
        default_factory=list,
        description="工资册明细，每项包含姓名、应发金额、实发金额",
        example=[
            {"姓名": "张三", "应发": 8500, "实发": 8500},
            {"姓名": "李四", "应发": 7200, "实发": 6800},
            {"姓名": "王五", "应发": 6500, "实发": 7100},
        ],
    )
    query: str = Field(default="生成报告", description="触发语句，默认为'生成报告'")


# ── 同步端点 ─────────────────────────────────────────────────────────────────
@router.post("/submit")
async def submit_report(payload: ReportRequest, request: Request):
    request_id = getattr(request.state, "request_id", "-")
    logger     = build_request_logger(__name__, request_id=request_id, thread_id=payload.thread_id)
    logger.info(
        "report_submit_received project=%s salary_count=%s",
        payload.project_meta.get("项目名称", "unknown"),
        len(payload.salary_data),
    )

    graph_input = {
        "thread_id":      payload.thread_id,
        "query":          payload.query or "生成报告",
        "project_meta":   payload.project_meta,
        "finance_data":   payload.finance_data,
        "personnel_data": payload.personnel_data,
        "salary_data":    payload.salary_data,
        "uploaded_files": [],
    }

    result = _run_graph(graph_input, payload.thread_id, logger)
    report_text = resolve_final_answer(result) or result.get("final_answer", "")

    logger.info("report_submit_completed chars=%s", len(report_text))
    return {
        "thread_id":     payload.thread_id,
        "project_name":  payload.project_meta.get("项目名称", ""),
        "highest_level": (result.get("risk_result") or {}).get("highest_level", ""),
        "risk_count":    len((result.get("risk_result") or {}).get("risk_flags", [])),
        "report":        report_text,
    }


# ── 流式端点 ─────────────────────────────────────────────────────────────────
@router.post("/stream")
async def stream_report(payload: ReportRequest, request: Request):
    request_id = getattr(request.state, "request_id", "-")
    logger     = build_request_logger(__name__, request_id=request_id, thread_id=payload.thread_id)

    graph_input = {
        "thread_id":      payload.thread_id,
        "query":          payload.query or "生成报告",
        "project_meta":   payload.project_meta,
        "finance_data":   payload.finance_data,
        "personnel_data": payload.personnel_data,
        "salary_data":    payload.salary_data,
        "uploaded_files": [],
    }

    async def _event_stream():
        import json
        latest_state: dict = {}
        yield f"event: start\ndata: {json.dumps({'thread_id': payload.thread_id}, ensure_ascii=False)}\n\n"
        try:
            async for mode, chunk in graph.astream(
                graph_input,
                config={"configurable": {"thread_id": payload.thread_id}},
                stream_mode=["updates", "values"],
            ):
                if mode == "values" and isinstance(chunk, dict):
                    latest_state = chunk
                    continue
                if mode != "updates" or not isinstance(chunk, dict):
                    continue
                node_name, node_payload = next(iter(chunk.items()))
                logger.info("report_stream_node node=%s", node_name)
                # 规则引擎执行完后推送风险摘要
                if node_name == "rule_engine_node" and isinstance(node_payload, dict):
                    rr = node_payload.get("risk_result") or {}
                    yield (
                        f"event: risk_computed\n"
                        f"data: {json.dumps({'highest_level': rr.get('highest_level'), 'risk_count': len(rr.get('risk_flags', []))}, ensure_ascii=False)}\n\n"
                    )
                else:
                    yield f"event: node\ndata: {json.dumps({'node': node_name}, ensure_ascii=False)}\n\n"

            report_text = resolve_final_answer(latest_state) or latest_state.get("final_answer", "")
            rr = latest_state.get("risk_result") or {}
            yield (
                f"event: final\n"
                f"data: {json.dumps({'report': report_text, 'highest_level': rr.get('highest_level', ''), 'risk_count': len(rr.get('risk_flags', []))}, ensure_ascii=False)}\n\n"
            )
            yield f"event: done\ndata: {json.dumps({'thread_id': payload.thread_id}, ensure_ascii=False)}\n\n"
        except Exception as exc:
            logger.exception("report_stream_failed: %s", exc)
            yield f"event: error\ndata: {json.dumps({'message': str(exc)}, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        _event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"},
    )


# ── 内部工具 ─────────────────────────────────────────────────────────────────
def _run_graph(payload: dict, thread_id: str, logger) -> dict:
    latest_state: dict = payload
    for mode, chunk in graph.stream(
        payload,
        config={"configurable": {"thread_id": thread_id}},
        stream_mode=["updates", "values"],
    ):
        if mode == "values" and isinstance(chunk, dict):
            latest_state = chunk
        elif mode == "updates" and isinstance(chunk, dict):
            node_name, _ = next(iter(chunk.items()))
            logger.info("report_graph_node node=%s", node_name)
    return latest_state
