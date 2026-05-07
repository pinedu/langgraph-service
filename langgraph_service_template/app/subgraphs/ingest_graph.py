from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor, as_completed

from langgraph.graph import END, START, StateGraph

from ..graph.context_loader import resolve_aggregated_text
from ..graph.heavy_state import put_heavy_payload
from ..graph.state import TemplateGraphState
from ..services.ocr_service import get_ocr_service
from ..settings import get_settings


IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff"}
TEXT_EXTENSIONS = {".txt"}
MARKDOWN_EXTENSIONS = {".md", ".markdown"}
CSV_EXTENSIONS = {".csv"}
DOCUMENT_OCR_EXTENSIONS = {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".xlsm"}


def filter_files(state: TemplateGraphState) -> TemplateGraphState:
    files = state.get("uploaded_files", [])
    txt_contents: list[str] = []
    csv_contents: list[str] = []
    md_contents: list[str] = []
    document_ocr_contents: list[str] = []
    image_ocr_contents: list[str] = []
    ocr_candidates: list[tuple[int, str, dict]] = []

    for index, file_item in enumerate(files):
        extension = (file_item.get("extension") or "").lower()
        content = file_item.get("content", "")
        content_type = (file_item.get("content_type") or "").lower()
        file_type = (file_item.get("type") or "").lower()
        if extension in TEXT_EXTENSIONS:
            txt_contents.append(content)
        elif extension in CSV_EXTENSIONS:
            csv_contents.append(content)
        elif extension in MARKDOWN_EXTENSIONS:
            md_contents.append(content)
        else:
            target = "image" if (
                file_type == "image" or extension in IMAGE_EXTENSIONS or content_type.startswith("image/")
            ) else "document"
            ocr_candidates.append((index, target, file_item))

    if ocr_candidates:
        for _, target, text in sorted(_run_ocr_batch(ocr_candidates), key=lambda item: item[0]):
            if target == "image":
                image_ocr_contents.append(text)
            else:
                document_ocr_contents.append(text)

    payload = {
        "txt_contents": txt_contents,
        "csv_contents": csv_contents,
        "md_contents": md_contents,
        "document_ocr_contents": document_ocr_contents,
        "image_ocr_contents": image_ocr_contents,
    }
    return {
        "ingest_payload_ref": put_heavy_payload("ingest_payload", payload),
        "ingest_payload_summary": (
            f"txt={len(txt_contents)}, csv={len(csv_contents)}, md={len(md_contents)}, "
            f"document={len(document_ocr_contents)}, image={len(image_ocr_contents)}"
        ),
        "txt_contents": [],
        "csv_contents": [],
        "md_contents": [],
        "document_ocr_contents": [],
        "image_ocr_contents": [],
    }


def _run_ocr_batch(ocr_candidates: list[tuple[int, str, dict]]) -> list[tuple[int, str, str]]:
    settings = get_settings()
    results: list[tuple[int, str, str]] = []
    max_workers = max(1, min(settings.ocr_max_parallel, len(ocr_candidates)))
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_map = {
            executor.submit(_run_one_ocr, index, target, file_item): (index, target, file_item)
            for index, target, file_item in ocr_candidates
        }
        for future in as_completed(future_map):
            index, target, file_item = future_map[future]
            try:
                results.append(future.result())
            except Exception as exc:
                results.append((index, target, f"[ocr-error] {file_item.get('name', '')}: {exc}"))
    return results


def _run_one_ocr(index: int, target: str, file_item: dict) -> tuple[int, str, str]:
    service = get_ocr_service()
    result = service.parse_document_sync(
        file_url=file_item.get("url", ""),
        file_name=file_item.get("name", ""),
        file_content=file_item.get("content", ""),
        content_type=file_item.get("content_type", ""),
        image_mode=(target == "image"),
    )
    text = (result.get("text") or "").strip()
    if text:
        return index, target, text
    return index, target, f"[ocr-error] {file_item.get('name', '')}: {result.get('message', 'no content')}"


def merge_texts(state: TemplateGraphState) -> TemplateGraphState:
    from ..graph.heavy_state import get_heavy_payload

    payload = get_heavy_payload(state.get("ingest_payload_ref", "")) or {}
    blocks: list[str] = []
    mapping = (
        ("Document OCR", payload.get("document_ocr_contents", [])),
        ("Image OCR", payload.get("image_ocr_contents", [])),
        ("CSV", payload.get("csv_contents", [])),
        ("TXT", payload.get("txt_contents", [])),
        ("Markdown", payload.get("md_contents", [])),
    )
    for title, items in mapping:
        if items:
            blocks.append(f"## {title}\n" + "\n".join(items))
    aggregated_text = "\n\n".join(blocks)
    return {
        "aggregated_text_ref": put_heavy_payload("aggregated_text", {"text": aggregated_text}),
        "aggregated_text_summary": aggregated_text[:240],
        "aggregated_text": "",
    }


def summarize_files(state: TemplateGraphState) -> TemplateGraphState:
    aggregated_text = resolve_aggregated_text(state)
    lines = [line.strip() for line in aggregated_text.splitlines() if line.strip()]
    title = lines[1] if len(lines) > 1 and lines[0].startswith("##") else (lines[0] if lines else "")
    title = re.sub(r"\s+", " ", title)
    summary = f"Uploaded materials prepared. title={title[:120] or 'unknown'} chars={len(aggregated_text)}"
    return {"file_summary": summary}


def build_ingest_graph():
    graph = StateGraph(TemplateGraphState)
    graph.add_node("filter_files", filter_files)
    graph.add_node("merge_texts", merge_texts)
    graph.add_node("summarize_files", summarize_files)
    graph.add_edge(START, "filter_files")
    graph.add_edge("filter_files", "merge_texts")
    graph.add_edge("merge_texts", "summarize_files")
    graph.add_edge("summarize_files", END)
    return graph.compile()
