"""Minimal example tools that new projects can replace with real business tools."""

from __future__ import annotations

from datetime import datetime

from langchain_core.tools import tool

from .summary_utils import build_tool_result


@tool
def echo_tool(text: str) -> str:
    """Echo user input back in a compact tool envelope."""
    return build_tool_result("echo_tool", {"echo": text})


@tool
def get_current_time() -> str:
    """Return current local timestamp in a compact tool envelope."""
    return build_tool_result("get_current_time", {"timestamp": datetime.now().isoformat()})
