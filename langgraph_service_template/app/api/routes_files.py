from __future__ import annotations

import base64
import logging
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile

from ..graph.context_loader import resolve_aggregated_text
from ..graph.state import FileItem
from ..logging_utils import build_request_logger
from ..settings import get_settings
from ..subgraphs.ingest_graph import CSV_EXTENSIONS, IMAGE_EXTENSIONS, MARKDOWN_EXTENSIONS, TEXT_EXTENSIONS, build_ingest_graph


router = APIRouter(prefix="/files", tags=["files"])
ingest_graph = build_ingest_graph()
LOGGER = logging.getLogger(__name__)


@router.get("/health")
async def files_health() -> dict:
    return {"status": "ok"}


@router.post("/upload-and-ingest")
async def upload_and_ingest(
    request: Request,
    files: list[UploadFile] = File(...),
) -> dict:
    settings = get_settings()
    request_id = getattr(request.state, "request_id", "-")
    logger = build_request_logger(__name__, request_id=request_id)
    if not files:
        raise HTTPException(status_code=400, detail="At least one file is required.")
    if len(files) > settings.max_upload_files:
        raise HTTPException(status_code=400, detail=f"At most {settings.max_upload_files} files are allowed.")
    uploaded_files: list[FileItem] = []
    for upload in files:
        uploaded_files.append(await _to_file_item(upload, settings, logger))
    result = ingest_graph.invoke({"uploaded_files": uploaded_files})
    aggregated_text = resolve_aggregated_text(result)
    logger.info("files_upload_completed uploaded_file_count=%s aggregated_text_chars=%s", len(files), len(aggregated_text))
    return {
        "ingest_payload_ref": result.get("ingest_payload_ref", ""),
        "ingest_payload_summary": result.get("ingest_payload_summary", ""),
        "aggregated_text_ref": result.get("aggregated_text_ref", ""),
        "aggregated_text_length": len(aggregated_text),
        "aggregated_text_preview": aggregated_text[:500],
        "file_summary": result.get("file_summary", ""),
        "uploaded_file_count": len(uploaded_files),
    }


async def _to_file_item(upload: UploadFile, settings, logger: logging.LoggerAdapter) -> FileItem:
    file_bytes = await upload.read()
    file_name = upload.filename or "uploaded-file"
    extension = Path(file_name).suffix.lower()
    content_type = upload.content_type or ""
    file_size_mb = len(file_bytes) / (1024 * 1024)
    if file_size_mb > settings.max_upload_file_mb:
        raise HTTPException(status_code=400, detail=f"File {file_name} exceeds {settings.max_upload_file_mb}MB.")
    file_type = "image" if extension in IMAGE_EXTENSIONS or content_type.startswith("image/") else "document"
    if file_type == "image" and file_size_mb > settings.max_image_file_mb:
        raise HTTPException(status_code=400, detail=f"Image file {file_name} exceeds {settings.max_image_file_mb}MB.")
    content = _encode_file_content(file_bytes, extension)
    logger.info("file_normalized name=%s extension=%s type=%s", file_name, extension, file_type)
    return {
        "name": file_name,
        "url": "",
        "type": file_type,
        "extension": extension,
        "content_type": content_type,
        "content": content,
    }


def _encode_file_content(file_bytes: bytes, extension: str) -> str:
    if extension in TEXT_EXTENSIONS | CSV_EXTENSIONS | MARKDOWN_EXTENSIONS:
        for encoding in ("utf-8", "utf-8-sig", "gb18030", "gbk"):
            try:
                return file_bytes.decode(encoding)
            except UnicodeDecodeError:
                continue
        return file_bytes.decode("utf-8", errors="replace")
    return base64.b64encode(file_bytes).decode("utf-8")
