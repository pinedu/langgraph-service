from __future__ import annotations

import base64
import mimetypes
from dataclasses import dataclass

import httpx

from ..settings import get_settings


@dataclass
class OCRPayload:
    filename: str
    file_bytes: bytes
    content_type: str


class OCRService:
    def __init__(self) -> None:
        settings = get_settings()
        self.base_url = settings.ocr_base_url.rstrip("/")
        self.timeout_seconds = settings.ocr_timeout_seconds
        self.verify_ssl = settings.ocr_verify_ssl
        self.backend = settings.ocr_backend
        self.lang_list = settings.ocr_lang_list
        self.table_enable_pdf = settings.ocr_table_enable_pdf
        self.table_enable_image = settings.ocr_table_enable_image
        self.auto_rotate_pdf = settings.ocr_auto_rotate_pdf
        self.auto_rotate_image = settings.ocr_auto_rotate_image

    def parse_document_sync(
        self,
        *,
        file_url: str = "",
        file_name: str = "",
        file_content: str = "",
        content_type: str = "",
        image_mode: bool = False,
    ) -> dict:
        payload = self._build_payload(
            file_url=file_url,
            file_name=file_name,
            file_content=file_content,
            content_type=content_type,
            default_filename="image.png" if image_mode else "document.pdf",
            default_content_type="image/png" if image_mode else "application/pdf",
        )
        return self._parse_sync(
            payload,
            table_enable=self.table_enable_image if image_mode else self.table_enable_pdf,
            auto_rotate=self.auto_rotate_image if image_mode else self.auto_rotate_pdf,
        )

    def _build_payload(
        self,
        *,
        file_url: str,
        file_name: str,
        file_content: str,
        content_type: str,
        default_filename: str,
        default_content_type: str,
    ) -> OCRPayload:
        normalized_name = (file_name or "").strip() or default_filename
        normalized_type = (content_type or "").strip()
        if file_content.strip():
            file_bytes = base64.b64decode(file_content.strip())
            normalized_name = self._ensure_filename_extension(normalized_name, normalized_type, default_filename)
            return OCRPayload(
                filename=normalized_name,
                file_bytes=file_bytes,
                content_type=self._normalize_content_type(normalized_type, normalized_name, default_content_type),
            )
        if not file_url.strip():
            raise ValueError("missing file_url or base64 file_content")
        with httpx.Client(follow_redirects=True, timeout=60, verify=self.verify_ssl) as client:
            response = client.get(file_url)
            response.raise_for_status()
            file_bytes = response.content
            normalized_type = normalized_type or response.headers.get("Content-Type", "")
        if not file_name.strip():
            normalized_name = file_url.split("?")[0].split("/")[-1] or default_filename
        normalized_name = self._ensure_filename_extension(normalized_name, normalized_type, default_filename)
        return OCRPayload(
            filename=normalized_name,
            file_bytes=file_bytes,
            content_type=self._normalize_content_type(normalized_type, normalized_name, default_content_type),
        )

    def _parse_sync(self, payload: OCRPayload, *, table_enable: bool, auto_rotate: bool) -> dict:
        with httpx.Client(timeout=self.timeout_seconds, verify=self.verify_ssl) as client:
            response = client.post(
                f"{self.base_url}/api/parse/sync",
                files={"file": (payload.filename, payload.file_bytes, payload.content_type)},
                data={
                    "backend": self.backend,
                    "lang_list": self.lang_list,
                    "formula_enable": "false",
                    "table_enable": str(table_enable).lower(),
                    "auto_rotate": str(auto_rotate).lower(),
                },
            )
        if response.status_code != 200:
            return {"text": "", "message": f"HTTP {response.status_code}: {response.text}"}
        data = response.json()
        if data.get("status") == "failed":
            return {"text": "", "message": f"OCR失败: {data.get('error') or 'unknown error'}"}
        return {"text": data.get("markdown") or data.get("text") or "", "message": "success"}

    def _ensure_filename_extension(self, file_name: str, content_type: str, default_filename: str) -> str:
        if "." in file_name:
            return file_name
        extension = mimetypes.guess_extension(content_type or "") or ""
        if not extension and "." in default_filename:
            extension = default_filename[default_filename.rfind(".") :]
        return f"{file_name}{extension or ''}"

    def _normalize_content_type(self, content_type: str, file_name: str, default_content_type: str) -> str:
        normalized = (content_type or "").strip()
        if normalized and normalized != "application/octet-stream":
            return normalized
        guessed_type, _ = mimetypes.guess_type(file_name)
        return guessed_type or default_content_type


def get_ocr_service() -> OCRService:
    return OCRService()
