"""
report_node
===========
LLM 负责报告文案渲染，不做任何数值计算和逻辑判断。
所有风险判定结果已由 rule_engine_node 完成并写入 state.risk_result。

该节点：
  1. 从 state 读取 risk_result + project_meta + finance_data 等
  2. 将结构化数据序列化注入提示词
  3. 调用 LLM 生成四章节 Markdown 报告
  4. 输出写入 answer_ref / final_answer
"""

from __future__ import annotations

import json
import logging

from langchain_core.messages import HumanMessage, SystemMessage

from ..context_loader import resolve_aggregated_text
from ..heavy_state import put_heavy_payload
from ..llm import build_assistant_llm
from ..prompting import load_prompt
from ..state import TemplateGraphState


_LOGGER = logging.getLogger(__name__)


# ── 报告章节渲染提示词（内嵌，与 prompts/report.txt 二选一）────────────────
_REPORT_SYSTEM_PROMPT = """
你是一个专业的工程项目合规与数据分析系统，负责面向建设单位领导生成《农民工工资及项目人员数据分析报告》。

## 你的职责
接收已由后台规则引擎计算完毕的结构化结果（JSON格式），严格按照四章节模板渲染报告。
**不得修改任何数值**，不得自行推断风险等级，风险判定结果已在 risk_flags 中明确给出。

## 输出格式要求（严格遵守）

### 一、 项目资金与工资专户运行情况
使用 Markdown 表格展示以下字段（数值格式：金额保留两位小数并加"元"，比率转为百分比保留两位小数）：
- 当前进度产值
- 累计进度产值
- 建设单位分账拨付至专户金额（累计拨付金额）
- 分账拨付率（payment_ratio）
- 本月专户工资发放金额
- 累计专户工资发放金额
- 专户余额（account_balance）

若审定周期数据存在，在表格后补一行说明审定周期天数及是否超期。

### 二、 人员管理与工资发放明细异常分析
1. 未知人员情况：发现人数、已追踪至实名制人数、占比。
2. 工资异常汇总表格：分超付、欠付两行，列出人数和涉及金额。
3. 如有明细（detail 字段），列出异常人员姓名及差额，每行一人。
4. 若某项数据为空或 0，注明"本期未发现异常"。

### 三、 项目综合风险评级与判定
根据 risk_flags 列表，逐条列出：
- 风险等级标签（🔴重度 / 🟡中度 / 🔵轻度）
- 风险类型
- 触发表象（使用 desc 字段内容）

若 risk_flags 为空，注明"本期未触发任何风险预警，项目运营合规"。

### 四、 管理建议与整改要求
根据触发的规则类型，逐条给出处置方案：
- 规则 A（合规风险）→ 【重点督办】按《保障农民工工资支付条例》整改，拒不整改将面临通报批评、信用扣分或停工处分。
- 规则 B（专户余额）→ 督促总包单位及时测算并补足专户资金，防范下期支付风险。
- 规则 C（超付）→ 【严格审查】核实劳资台账，排查是否涉嫌套取专户资金。
- 规则 D（欠付）→ 【限期整改】限期要求总包单位全额补发，避免群体性事件。
- 规则 E（未知人员）→ 【强化管控】发函要求施工单位加强实名制通道管理，落实"先签合同后进场，先实名后考勤"制度，相关文书必须留痕。
- 规则 F（审定超期）→ 督促各方加快进度审定流程，确保按期完成。

## 注意事项
- 报告语言：正式、专业、简洁，适合建设单位领导阅读。
- 数值必须与输入 JSON 完全一致，不得四舍五入或修改。
- 章节标题使用 ### 三级标题。
- 输出纯 Markdown，不要有任何额外解释或 JSON 代码块。
""".strip()


def generate_report(state: TemplateGraphState) -> TemplateGraphState:
    """
    从 state 读取 risk_result，调用 LLM 渲染四章节 Markdown 报告。
    若 risk_result 为空（数据未传入），退回到通用 respond 逻辑。
    """
    risk_result  = state.get("risk_result") or {}
    project_meta = state.get("project_meta") or {}
    finance_data = state.get("finance_data") or {}
    personnel    = state.get("personnel_data") or {}

    if not risk_result:
        _LOGGER.warning("report_node: risk_result 为空，退回通用回复")
        placeholder = "暂未获取到本期业务数据，无法生成报告。请先上传进度审定表、工资册等文件或传入结构化数据。"
        ref = put_heavy_payload("answer", {"text": placeholder})
        return {"answer_ref": ref, "answer_summary": placeholder[:240], "final_answer": ""}

    # ── 构建注入给 LLM 的上下文 ──────────────────────────────────────────────
    context = {
        "project_meta": project_meta,
        "finance_data":  finance_data,
        "personnel_data": personnel,
        "computed_results": {
            "payment_ratio":     risk_result.get("payment_ratio"),
            "account_balance":   risk_result.get("account_balance"),
            "unknown_ratio":     risk_result.get("unknown_ratio"),
            "overpay_count":     risk_result.get("overpay_count"),
            "underpay_count":    risk_result.get("underpay_count"),
            "overpay_amount":    risk_result.get("overpay_amount"),
            "underpay_amount":   risk_result.get("underpay_amount"),
            "review_cycle_days": risk_result.get("review_cycle_days"),
            "cur_output":        risk_result.get("cur_output"),
            "cum_output":        risk_result.get("cum_output"),
            "cur_payment":       risk_result.get("cur_payment"),
            "cum_payment":       risk_result.get("cum_payment"),
            "monthly_release":   risk_result.get("monthly_release"),
            "cum_release":       risk_result.get("cum_release"),
            "total_staff":       risk_result.get("total_staff"),
            "unknown_count":     risk_result.get("unknown_count"),
            "tracked_count":     risk_result.get("tracked_count"),
            "threshold":         risk_result.get("threshold"),
        },
        "risk_flags":    risk_result.get("risk_flags", []),
        "highest_level": risk_result.get("highest_level", "无风险"),
    }

    user_content = (
        f"请根据以下已计算完毕的数据，严格按照四章节模板生成报告。\n\n"
        f"```json\n{json.dumps(context, ensure_ascii=False, indent=2)}\n```"
    )

    # ── 尝试调用 LLM ────────────────────────────────────────────────────────
    try:
        # 优先读取 prompts/report.txt；不存在则使用内嵌提示词
        try:
            system_prompt = load_prompt("report.txt")
        except FileNotFoundError:
            system_prompt = _REPORT_SYSTEM_PROMPT

        llm = build_assistant_llm()
        response = llm.invoke([
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_content),
        ])
        answer = str(response.content).strip()

    except Exception as exc:
        _LOGGER.exception("report_node LLM 调用失败: %s", exc)
        # 降级：返回纯数据摘要，不渲染完整报告
        answer = _fallback_summary(risk_result, project_meta)

    ref = put_heavy_payload("answer", {"text": answer})
    _LOGGER.info(
        "report_node completed project=%s answer_chars=%s risk_count=%s",
        project_meta.get("项目名称", "unknown"),
        len(answer),
        len(risk_result.get("risk_flags", [])),
    )
    return {
        "answer_ref":     ref,
        "answer_summary": answer[:240],
        "final_answer":   "",
    }


def _fallback_summary(risk_result: dict, meta: dict) -> str:
    """LLM 不可用时的纯文本降级输出。"""
    flags = risk_result.get("risk_flags", [])
    lines = [
        f"# {meta.get('项目名称', '项目')} 风险摘要（降级模式）",
        "",
        f"- 分账拨付率：{risk_result.get('payment_ratio', 0):.2%}",
        f"- 专户余额：{risk_result.get('account_balance', 0):,.2f} 元",
        f"- 超付人数：{risk_result.get('overpay_count', 0)}",
        f"- 欠付人数：{risk_result.get('underpay_count', 0)}",
        f"- 未知人员占比：{risk_result.get('unknown_ratio', 0):.2%}",
        "",
        "## 风险清单",
    ]
    if not flags:
        lines.append("本期未触发任何风险预警。")
    for f in flags:
        lines.append(f"- 【{f.get('level', '')}】{f.get('type', '')}：{f.get('desc', '')}")
    return "\n".join(lines)
