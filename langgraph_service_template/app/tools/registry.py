"""Central registry for template tools."""

from .basic_tools import echo_tool, get_current_time


ALL_TEMPLATE_TOOLS = [
    echo_tool,
    get_current_time,
]
