from ..state import FileItem, TemplateGraphState


def normalize_input(state: TemplateGraphState) -> TemplateGraphState:
    files = state.get("uploaded_files") or []
    normalized_files: list[FileItem] = []
    for file_item in files:
        name = file_item.get("name", "")
        extension = ""
        if "." in name:
            extension = "." + name.rsplit(".", 1)[-1].lower()
        normalized_files.append(
            {
                "name": name,
                "url": file_item.get("url", ""),
                "type": file_item.get("type", "document"),
                "extension": file_item.get("extension", extension),
                "content_type": file_item.get("content_type", ""),
                "content": file_item.get("content", ""),
            }
        )
    return {
        "thread_id": state.get("thread_id", ""),
        "query": (state.get("query") or "").strip(),
        "uploaded_files": normalized_files,
        "messages": state.get("messages", []),
        "errors": state.get("errors", []),
    }
