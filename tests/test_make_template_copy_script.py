from pathlib import Path


def test_make_template_copy_script_exists():
    script = Path(__file__).resolve().parents[1] / "make_template_copy.sh"
    assert script.exists()
    content = script.read_text(encoding="utf-8")
    assert "Usage:" in content
    assert "langgraph_service_template" in content
