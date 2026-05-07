from typing import Annotated, Literal

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages
from typing_extensions import TypedDict


Intent = Literal["respond", "agent"]


class FileItem(TypedDict, total=False):
    name: str
    url: str
    type: str
    extension: str
    content_type: str
    content: str


class TemplateGraphState(TypedDict, total=False):
    thread_id: str
    query: str
    messages: Annotated[list[AnyMessage], add_messages]
    memory_context: str
    memory_summary: str
    uploaded_files: list[FileItem]

    ingest_payload_ref: str
    ingest_payload_summary: str
    txt_contents: list[str]
    csv_contents: list[str]
    md_contents: list[str]
    document_ocr_contents: list[str]
    image_ocr_contents: list[str]
    aggregated_text_ref: str
    aggregated_text_summary: str
    aggregated_text: str
    file_summary: str

    intent: Intent
    answer_ref: str
    answer_summary: str
    final_answer: str
    agent_output: str
    errors: list[str]
