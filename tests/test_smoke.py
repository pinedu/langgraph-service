import sys
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from langgraph_service_template.app.main import create_app
from langgraph_service_template.app.tools.registry import ALL_TEMPLATE_TOOLS


def test_files_health():
    client = TestClient(create_app())
    response = client.get("/files/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_chat_invoke_json(monkeypatch):
    class FakeGraph:
        def stream(self, payload, config=None, stream_mode=None):
            yield ("updates", {"normalize_input": {"thread_id": payload["thread_id"]}})
            yield (
                "values",
                {
                    "final_answer": "template ok",
                    "intent": "respond",
                    "memory_context": "",
                    "file_summary": "",
                },
            )

        async def astream(self, payload, config=None, stream_mode=None):
            yield (
                "values",
                {
                    "final_answer": "template ok",
                    "intent": "respond",
                    "memory_context": "",
                    "file_summary": "",
                },
            )

    monkeypatch.setattr("langgraph_service_template.app.api.routes_chat.graph", FakeGraph())
    client = TestClient(create_app())
    response = client.post("/chat/invoke", json={"thread_id": "t1", "query": "hello"})
    assert response.status_code == 200
    assert response.json()["final_answer"] == "template ok"


def test_tools_registry_not_empty():
    assert len(ALL_TEMPLATE_TOOLS) >= 1
