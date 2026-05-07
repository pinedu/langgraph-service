"""
normalize_input
===============
在原有文件归一化逻辑基础上，新增薪莫愁业务字段的解析与校验。
支持两种传入方式：
  1. uploaded_files 中含有 application/json 文件  → 解析 JSON 业务数据
  2. query 直接携带 JSON 字符串（调试/API 直推模式）→ 解析 JSON 业务数据
  3. 普通文件上传（PDF/Excel/图片）               → 走 OCR 流程，业务字段留空
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from ..state import FileItem, TemplateGraphState


_LOGGER = logging.getLogger(__name__)

# 约定的 JSON 数据字段名（大小写不敏感匹配）
_BUSINESS_JSON_KEYS = {
    "project_meta", "finance_data", "personnel_data", "salary_data",
    # 中文 key 别名
    "项目基本信息", "资金类数据", "人员类数据", "薪资类数据",
}


def normalize_input(state: TemplateGraphState) -> TemplateGraphState:
    files = state.get("uploaded_files") or []
    query = (state.get("query") or "").strip()

    # ── 1. 归一化文件列表（原有逻辑） ────────────────────────────────────────
    normalized_files: list[FileItem] = []
    json_payloads: list[dict] = []   # 从文件中解析出的业务 JSON

    for file_item in files:
        name      = file_item.get("name", "")
        extension = ""
        if "." in name:
            extension = "." + name.rsplit(".", 1)[-1].lower()

        content_type = (file_item.get("content_type") or "").lower()
        content      = file_item.get("content", "")

        # 检测是否是 JSON 业务数据文件
        if extension == ".json" or content_type in ("application/json", "text/json"):
            payload = _try_parse_json(content, source=name)
            if payload:
                json_payloads.append(payload)
            continue   # JSON 文件不加入 OCR 流程

        normalized_files.append({
            "name":         name,
            "url":          file_item.get("url", ""),
            "type":         file_item.get("type", "document"),
            "extension":    file_item.get("extension", extension),
            "content_type": content_type,
            "content":      content,
        })

    # ── 2. 尝试从 query 中解析内嵌 JSON（API 直推模式） ────────────────────
    if not json_payloads and query.lstrip().startswith("{"):
        payload = _try_parse_json(query, source="query")
        if payload and _is_business_payload(payload):
            json_payloads.append(payload)
            query = ""   # query 已被消费，清空避免重复注入

    # ── 3. 合并所有 JSON 业务数据 ────────────────────────────────────────────
    project_meta  = state.get("project_meta") or {}
    finance_data  = state.get("finance_data") or {}
    personnel_data = state.get("personnel_data") or {}
    salary_data   = list(state.get("salary_data") or [])

    for payload in json_payloads:
        project_meta   = {**project_meta,   **_extract(payload, "project_meta",   "项目基本信息")}
        finance_data   = {**finance_data,   **_extract(payload, "finance_data",    "资金类数据")}
        personnel_data = {**personnel_data, **_extract(payload, "personnel_data",  "人员类数据")}
        # 工资册：支持追加合并
        new_salary = _extract_list(payload, "salary_data", "薪资类数据")
        if new_salary:
            salary_data.extend(new_salary)

    # ── 4. 构建返回 state ─────────────────────────────────────────────────────
    return {
        "thread_id":       state.get("thread_id", ""),
        "query":           query,
        "uploaded_files":  normalized_files,
        "messages":        state.get("messages", []),
        "errors":          state.get("errors", []),
        # 薪莫愁业务字段
        "project_meta":    project_meta,
        "finance_data":    finance_data,
        "personnel_data":  personnel_data,
        "salary_data":     salary_data,
    }


# ── 辅助函数 ──────────────────────────────────────────────────────────────────

def _try_parse_json(text: str, source: str = "") -> dict | None:
    """尝试将字符串解析为 dict，失败静默返回 None。"""
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            return obj
    except (json.JSONDecodeError, TypeError):
        pass
    if text.strip():
        _LOGGER.debug("normalize_input: %s 内容无法解析为 JSON dict", source)
    return None


def _is_business_payload(payload: dict) -> bool:
    """判断 dict 是否包含薪莫愁业务字段。"""
    keys = {k.lower() for k in payload}
    return bool(keys & {k.lower() for k in _BUSINESS_JSON_KEYS})


def _extract(payload: dict, *aliases: str) -> dict:
    """从 payload 中按候选 key 名提取子 dict，不存在返回空 dict。"""
    for alias in aliases:
        val = payload.get(alias)
        if isinstance(val, dict):
            return val
    return {}


def _extract_list(payload: dict, *aliases: str) -> list:
    """从 payload 中按候选 key 名提取列表，不存在返回空列表。"""
    for alias in aliases:
        val = payload.get(alias)
        if isinstance(val, list):
            return val
    return []
