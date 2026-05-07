from ..state import TemplateGraphState


def should_ingest_files(state: TemplateGraphState) -> str:
    return "ingest" if state.get("uploaded_files") else "skip"


def summarize_ingest_result(state: TemplateGraphState) -> TemplateGraphState:
    file_summary = (state.get("file_summary") or "").strip()
    if not file_summary:
        return {}
    return {"agent_output": file_summary}
