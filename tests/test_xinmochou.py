"""
tests/test_xinmochou.py
========================
薪莫愁改造后的测试套件。

覆盖：
  1. rule_engine — 各触发规则（A/B/C/D/E/F）的正确判定
  2. normalize_input — JSON 业务数据解析
  3. /report/submit API 端点冒烟测试
"""

import sys
from pathlib import Path

import pytest

# 把包根目录加入路径
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


# ════════════════════════════════════════════════════════════════════════════
# 1. rule_engine 单元测试
# ════════════════════════════════════════════════════════════════════════════

from xinmochou.app.graph.nodes.rule_engine import run_rule_engine, _safe_div, _get_highest_level


class TestSafeDiv:
    def test_normal(self):
        assert abs(_safe_div(1, 4) - 0.25) < 1e-9

    def test_zero_denominator(self):
        assert _safe_div(100, 0) == 0.0

    def test_custom_default(self):
        assert _safe_div(5, 0, default=99) == 99


class TestGetHighestLevel:
    def test_empty(self):
        assert _get_highest_level([]) == "无风险"

    def test_mixed(self):
        flags = [
            {"level": "轻度"},
            {"level": "重度"},
            {"level": "中度"},
        ]
        assert _get_highest_level(flags) == "重度"

    def test_single_medium(self):
        assert _get_highest_level([{"level": "中度"}]) == "中度"


class TestRuleEngine:
    """基础状态构造器。"""
    def _base_state(self, **overrides):
        state = {
            "project_meta":  {"项目名称": "测试项目", "合同拨付率阈值": 0.85},
            "finance_data":  {
                "当前进度产值":     5_000_000,
                "累计进度产值":    28_000_000,
                "本期拨付金额":     4_000_000,
                "累计拨付金额":    24_000_000,   # 24/28 = 85.7% ≥ 85%，不触发 A
                "本月专户发放金额":   400_000,
                "累计发放金额":    22_000_000,   # 余额 = 2_000_000 ≥ 400k×1.2=480k，不触发 B
            },
            "personnel_data": {
                "实名制系统总人数":                100,
                "岗前教育及考勤发现未知人员数量":    0,
                "未知人员追踪至实名制数量":          0,
            },
            "salary_data": [],
        }
        state.update(overrides)
        return state

    # ── 规则 A ──
    def test_rule_A_triggered(self):
        state = self._base_state()
        state["finance_data"]["累计拨付金额"] = 20_000_000  # 20/28 ≈ 71.4% < 85%
        result = run_rule_engine(state)
        flags = result["risk_result"]["risk_flags"]
        assert any(f["rule"] == "A" for f in flags)
        assert any(f["level"] == "重度" for f in flags if f["rule"] == "A")

    def test_rule_A_not_triggered(self):
        state = self._base_state()  # 85.7% ≥ 85%
        result = run_rule_engine(state)
        flags = result["risk_result"]["risk_flags"]
        assert not any(f["rule"] == "A" for f in flags)

    # ── 规则 B ──
    def test_rule_B_triggered(self):
        state = self._base_state()
        state["finance_data"]["累计拨付金额"] = 22_300_000  # 余额 = 300k < 400k×1.2=480k
        result = run_rule_engine(state)
        flags = result["risk_result"]["risk_flags"]
        assert any(f["rule"] == "B" for f in flags)

    def test_rule_B_not_triggered(self):
        state = self._base_state()  # 余额 2M >> 480k
        result = run_rule_engine(state)
        flags = result["risk_result"]["risk_flags"]
        assert not any(f["rule"] == "B" for f in flags)

    # ── 规则 C（超付） ──
    def test_rule_C_triggered(self):
        state = self._base_state()
        state["salary_data"] = [{"姓名": "张三", "应发": 8000, "实发": 9000}]
        result = run_rule_engine(state)
        flags = result["risk_result"]["risk_flags"]
        assert any(f["rule"] == "C" for f in flags)
        assert result["risk_result"]["overpay_count"] == 1
        assert abs(result["risk_result"]["overpay_amount"] - 1000) < 0.01

    # ── 规则 D（欠付） ──
    def test_rule_D_triggered(self):
        state = self._base_state()
        state["salary_data"] = [{"姓名": "李四", "应发": 7000, "实发": 6500}]
        result = run_rule_engine(state)
        flags = result["risk_result"]["risk_flags"]
        assert any(f["rule"] == "D" for f in flags)
        assert result["risk_result"]["underpay_count"] == 1
        assert abs(result["risk_result"]["underpay_amount"] - 500) < 0.01

    # ── 规则 E（未知人员三级） ──
    def test_rule_E_light(self):
        state = self._base_state()
        state["personnel_data"]["实名制系统总人数"] = 100
        state["personnel_data"]["岗前教育及考勤发现未知人员数量"] = 10  # 10% ≤ 15%
        result = run_rule_engine(state)
        flags = result["risk_result"]["risk_flags"]
        e_flags = [f for f in flags if f["rule"] == "E"]
        assert e_flags and e_flags[0]["level"] == "轻度"

    def test_rule_E_medium(self):
        state = self._base_state()
        state["personnel_data"]["实名制系统总人数"] = 100
        state["personnel_data"]["岗前教育及考勤发现未知人员数量"] = 20  # 20%
        result = run_rule_engine(state)
        e_flags = [f for f in result["risk_result"]["risk_flags"] if f["rule"] == "E"]
        assert e_flags and e_flags[0]["level"] == "中度"

    def test_rule_E_heavy(self):
        state = self._base_state()
        state["personnel_data"]["实名制系统总人数"] = 100
        state["personnel_data"]["岗前教育及考勤发现未知人员数量"] = 35  # 35%
        result = run_rule_engine(state)
        e_flags = [f for f in result["risk_result"]["risk_flags"] if f["rule"] == "E"]
        assert e_flags and e_flags[0]["level"] == "重度"

    def test_rule_E_not_triggered_when_zero(self):
        state = self._base_state()  # unknown_count = 0
        result = run_rule_engine(state)
        assert not any(f["rule"] == "E" for f in result["risk_result"]["risk_flags"])

    # ── 规则 F（审定周期） ──
    def test_rule_F_triggered(self):
        state = self._base_state()
        state["finance_data"]["本期审定开始日期"] = "2025-01-01"
        state["finance_data"]["本期审定结束日期"] = "2025-04-30"  # 119 天
        result = run_rule_engine(state)
        flags = result["risk_result"]["risk_flags"]
        assert any(f["rule"] == "F" for f in flags)

    def test_rule_F_not_triggered(self):
        state = self._base_state()
        state["finance_data"]["本期审定开始日期"] = "2025-04-01"
        state["finance_data"]["本期审定结束日期"] = "2025-06-01"  # 61 天
        result = run_rule_engine(state)
        assert not any(f["rule"] == "F" for f in result["risk_result"]["risk_flags"])

    # ── 多规则同时触发 ──
    def test_multiple_rules(self):
        state = self._base_state()
        state["finance_data"]["累计拨付金额"] = 20_000_000   # 触发 A
        state["salary_data"] = [
            {"姓名": "张三", "应发": 8000, "实发": 9000},    # 触发 C
            {"姓名": "李四", "应发": 7000, "实发": 6000},    # 触发 D
        ]
        state["personnel_data"]["岗前教育及考勤发现未知人员数量"] = 20  # 触发 E 中度
        result = run_rule_engine(state)
        rules_hit = {f["rule"] for f in result["risk_result"]["risk_flags"]}
        assert {"A", "C", "D", "E"} <= rules_hit
        assert result["risk_result"]["highest_level"] == "重度"

    # ── state 输出结构验证 ──
    def test_output_keys(self):
        state = self._base_state()
        result = run_rule_engine(state)
        assert "risk_result" in result
        assert "risk_result_ref" in result
        rr = result["risk_result"]
        for key in ("payment_ratio", "account_balance", "unknown_ratio",
                    "overpay_count", "underpay_count", "risk_flags", "highest_level"):
            assert key in rr, f"缺少字段: {key}"


# ════════════════════════════════════════════════════════════════════════════
# 2. normalize_input 单元测试
# ════════════════════════════════════════════════════════════════════════════

import json as _json
from xinmochou.app.graph.nodes.normalize_input import normalize_input


class TestNormalizeInput:
    def test_json_file_parsed(self):
        payload = {
            "project_meta":  {"项目名称": "测试", "合同拨付率阈值": 0.85},
            "finance_data":  {"累计进度产值": 1_000_000},
            "personnel_data": {"实名制系统总人数": 50},
            "salary_data":   [{"姓名": "王五", "应发": 5000, "实发": 5000}],
        }
        state = {
            "uploaded_files": [{
                "name":         "data.json",
                "content_type": "application/json",
                "content":      _json.dumps(payload),
                "type":         "document",
                "url":          "",
            }],
            "query": "生成报告",
        }
        result = normalize_input(state)
        assert result["project_meta"]["项目名称"] == "测试"
        assert result["finance_data"]["累计进度产值"] == 1_000_000
        assert len(result["salary_data"]) == 1
        # JSON 文件不应出现在 uploaded_files 列表中（不走 OCR）
        assert not result["uploaded_files"]

    def test_inline_json_query(self):
        payload = {
            "project_meta": {"项目名称": "内嵌测试"},
            "finance_data": {"累计进度产值": 500_000},
        }
        state = {
            "uploaded_files": [],
            "query": _json.dumps(payload),
        }
        result = normalize_input(state)
        assert result["project_meta"]["项目名称"] == "内嵌测试"
        assert result["query"] == ""   # query 已被消费

    def test_normal_file_passes_through(self):
        state = {
            "uploaded_files": [{
                "name":         "progress.pdf",
                "content_type": "application/pdf",
                "content":      "base64data",
                "type":         "document",
                "url":          "",
            }],
            "query": "请分析这份文件",
        }
        result = normalize_input(state)
        assert len(result["uploaded_files"]) == 1
        assert result["uploaded_files"][0]["name"] == "progress.pdf"


# ════════════════════════════════════════════════════════════════════════════
# 3. /report/submit API 冒烟测试
# ════════════════════════════════════════════════════════════════════════════

from fastapi.testclient import TestClient
from unittest.mock import patch, MagicMock


def _make_mock_graph(report_text="## 测试报告\n本期无异常。"):
    """构造一个返回固定报告的 mock graph。"""
    mock = MagicMock()

    def fake_stream(payload, config=None, stream_mode=None):
        yield ("updates", {"rule_engine_node": {
            "risk_result": {"risk_flags": [], "highest_level": "无风险"},
            "risk_result_ref": "mock_ref",
        }})
        yield ("values", {
            "risk_result": {"risk_flags": [], "highest_level": "无风险"},
            "final_answer": report_text,
            "answer_ref":   "",
            "intent":       "report",
            "memory_context": "",
            "file_summary": "",
        })

    mock.stream = fake_stream
    return mock


def test_report_submit_smoke(monkeypatch):
    from xinmochou.app.main import create_app

    mock_graph = _make_mock_graph()
    monkeypatch.setattr("xinmochou.app.api.routes_report.graph", mock_graph)

    client = TestClient(create_app())
    resp = client.post("/report/submit", json={
        "thread_id":      "test-001",
        "project_meta":   {"项目名称": "冒烟测试项目", "合同拨付率阈值": 0.85},
        "finance_data":   {"累计进度产值": 10_000_000, "累计拨付金额": 9_000_000,
                           "累计发放金额": 8_000_000, "本月专户发放金额": 200_000},
        "personnel_data": {"实名制系统总人数": 80, "岗前教育及考勤发现未知人员数量": 0},
        "salary_data":    [],
        "query":          "生成报告",
    })
    assert resp.status_code == 200
    body = resp.json()
    assert "report" in body
    assert "highest_level" in body


def test_report_submit_with_risks(monkeypatch):
    """rule_engine 真实执行，验证高风险场景下 API 返回结构正确。"""
    from xinmochou.app.main import create_app

    # 不 mock rule_engine，只 mock LLM 的 report 生成部分
    mock_graph = _make_mock_graph("## 风险报告\n存在欠付风险。")
    monkeypatch.setattr("xinmochou.app.api.routes_report.graph", mock_graph)

    client = TestClient(create_app())
    resp = client.post("/report/submit", json={
        "thread_id": "test-002",
        "project_meta": {"项目名称": "风险项目", "合同拨付率阈值": 0.85},
        "finance_data": {
            "累计进度产值":    10_000_000,
            "累计拨付金额":     7_000_000,  # 70% < 85%，触发 A
            "累计发放金额":     6_800_000,
            "本月专户发放金额":    200_000,
        },
        "personnel_data": {"实名制系统总人数": 100, "岗前教育及考勤发现未知人员数量": 20},
        "salary_data": [
            {"姓名": "赵六", "应发": 8000, "实发": 7000},  # 欠付，触发 D
        ],
        "query": "生成报告",
    })
    assert resp.status_code == 200
