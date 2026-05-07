"""
rule_engine_node
================
纯 Python 确定性计算，不调用 LLM。
严格对应《AI报告规则生成提示词》第 2、3 节和《薪莫愁报告生成逻辑》Rule A~E。

计算顺序：
  1. 拨付率   = 累计拨付金额 / 累计进度产值
  2. 专户余额 = 累计拨付金额 - 累计发放金额
  3. 审定周期（天数，可选）
  4. 薪资异常遍历：超付 / 欠付
  5. 未知人员占比 = 发现未知人员数量 / 实名制系统总人数

风险判定（多条满足则全部写入 risk_flags）：
  A 拨付率 < 合同约定阈值          → 重度合规风险
  B 专户余额 < 本月发放 × 1.2     → 中度劳资纠纷风险
  C 存在超付人员                   → 中度劳资纠纷风险
  D 存在欠付人员                   → 重度欠薪风险
  E 未知人员占比分三级              → 轻/中/重度劳资纠纷风险
  F 审定周期 > 90 天（可选）        → 轻度合规风险
"""

from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Any

from ..heavy_state import put_heavy_payload
from ..state import TemplateGraphState


_LOGGER = logging.getLogger(__name__)

# 专户余额预警系数（可在 Settings 里配置，暂时硬编码）
_BALANCE_WARNING_COEFFICIENT = 1.2
# 审定周期预警阈值（天）
_REVIEW_CYCLE_WARNING_DAYS = 90


def _safe_div(numerator: float, denominator: float, default: float = 0.0) -> float:
    """除法防零。"""
    if denominator == 0:
        return default
    return numerator / denominator


def _parse_date(value: Any) -> date | None:
    """将字符串或 date 对象统一转为 date，解析失败返回 None。"""
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d"):
            try:
                return datetime.strptime(value, fmt).date()
            except ValueError:
                continue
    return None


def run_rule_engine(state: TemplateGraphState) -> TemplateGraphState:
    """
    读取 state 中的业务数据，执行计算与风险判定，
    将结果写入 state.risk_result 并持久化到 heavy_state。
    """
    finance   = state.get("finance_data") or {}
    personnel = state.get("personnel_data") or {}
    salary    = state.get("salary_data") or []
    meta      = state.get("project_meta") or {}

    # ── 1. 资金计算 ──────────────────────────────────────────────────────────
    cum_payment      = float(finance.get("累计拨付金额", 0))
    cum_output       = float(finance.get("累计进度产值", 0))
    cur_output       = float(finance.get("当前进度产值", 0))
    cur_payment      = float(finance.get("本期拨付金额", 0))
    monthly_release  = float(finance.get("本月专户发放金额", 0))
    cum_release      = float(finance.get("累计发放金额", 0))

    payment_ratio    = _safe_div(cum_payment, cum_output)
    account_balance  = cum_payment - cum_release
    threshold        = float(meta.get("合同拨付率阈值", 0.0))

    # ── 2. 审定周期（可选）────────────────────────────────────────────────────
    review_cycle_days: int | None = None
    review_start = _parse_date(finance.get("本期审定开始日期"))
    review_end   = _parse_date(finance.get("本期审定结束日期") or meta.get("报告截止日期"))
    if review_start and review_end:
        review_cycle_days = (review_end - review_start).days

    # ── 3. 薪资异常遍历 ────────────────────────────────────────────────────────
    overpay_records:  list[dict] = []
    underpay_records: list[dict] = []

    for record in salary:
        should_pay = float(record.get("应发", record.get("应发金额", 0)))
        actual_pay = float(record.get("实发", record.get("实发金额", 0)))
        if actual_pay > should_pay:
            overpay_records.append({
                "姓名":   record.get("姓名", "—"),
                "应发":   should_pay,
                "实发":   actual_pay,
                "差额":   round(actual_pay - should_pay, 2),
            })
        elif actual_pay < should_pay:
            underpay_records.append({
                "姓名":   record.get("姓名", "—"),
                "应发":   should_pay,
                "实发":   actual_pay,
                "差额":   round(should_pay - actual_pay, 2),
            })

    overpay_amount  = round(sum(r["差额"] for r in overpay_records), 2)
    underpay_amount = round(sum(r["差额"] for r in underpay_records), 2)

    # ── 4. 人员计算 ────────────────────────────────────────────────────────────
    total_staff   = max(int(personnel.get("实名制系统总人数", 0)), 1)  # 防除零
    unknown_count = int(personnel.get("岗前教育及考勤发现未知人员数量",
                                      personnel.get("发现未知人员数量", 0)))
    tracked_count = int(personnel.get("未知人员追踪至实名制数量", 0))
    unknown_ratio = _safe_div(unknown_count, total_staff)

    # ── 5. 风险判定 ────────────────────────────────────────────────────────────
    risk_flags: list[dict] = []

    # 规则 A：分账拨付不达标
    if cum_output > 0 and payment_ratio < threshold:
        risk_flags.append({
            "rule":  "A",
            "level": "重度",
            "type":  "合规风险",
            "desc":  f"当前分账拨付率 {payment_ratio:.1%}，低于合同约定阈值 {threshold:.1%}",
        })

    # 规则 B：专户余额不足
    if monthly_release > 0 and account_balance < monthly_release * _BALANCE_WARNING_COEFFICIENT:
        risk_flags.append({
            "rule":  "B",
            "level": "中度",
            "type":  "劳资纠纷风险",
            "desc":  (
                f"专户余额 {account_balance:,.2f} 元，"
                f"低于本月发放额 {monthly_release:,.2f} 元 × {_BALANCE_WARNING_COEFFICIENT} 倍预警线"
            ),
        })

    # 规则 C：工资超付
    if overpay_records:
        risk_flags.append({
            "rule":   "C",
            "level":  "中度",
            "type":   "劳资纠纷风险",
            "desc":   f"存在 {len(overpay_records)} 名人员实发超过应发，涉及金额 {overpay_amount:,.2f} 元",
            "detail": overpay_records,
        })

    # 规则 D：工资欠付
    if underpay_records:
        risk_flags.append({
            "rule":   "D",
            "level":  "重度",
            "type":   "欠薪风险",
            "desc":   f"存在 {len(underpay_records)} 名人员实发低于应发，涉及金额 {underpay_amount:,.2f} 元",
            "detail": underpay_records,
        })

    # 规则 E：未知人员
    if unknown_count > 0:
        if unknown_ratio <= 0.15:
            e_level = "轻度"
        elif unknown_ratio <= 0.30:
            e_level = "中度"
        else:
            e_level = "重度"
        risk_flags.append({
            "rule":          "E",
            "level":         e_level,
            "type":          "劳资纠纷风险",
            "desc":          f"发现未知人员 {unknown_count} 人，占实名制总人数 {unknown_ratio:.1%}",
            "unknown_ratio": unknown_ratio,
            "unknown_count": unknown_count,
            "tracked_count": tracked_count,
        })

    # 规则 F：审定周期过长（可选，数据存在时才判定）
    if review_cycle_days is not None and review_cycle_days > _REVIEW_CYCLE_WARNING_DAYS:
        risk_flags.append({
            "rule":  "F",
            "level": "轻度",
            "type":  "合规风险",
            "desc":  f"本期进度审定周期 {review_cycle_days} 天，超过 {_REVIEW_CYCLE_WARNING_DAYS} 天预警线",
        })

    # ── 6. 汇总结果 ────────────────────────────────────────────────────────────
    result: dict = {
        # 计算结果
        "payment_ratio":       round(payment_ratio, 6),
        "account_balance":     account_balance,
        "unknown_ratio":       round(unknown_ratio, 6),
        "overpay_count":       len(overpay_records),
        "underpay_count":      len(underpay_records),
        "overpay_amount":      overpay_amount,
        "underpay_amount":     underpay_amount,
        "review_cycle_days":   review_cycle_days,
        # 原始数据快照（报告渲染时直接读取，不需要重新从 state 拼）
        "cur_output":          cur_output,
        "cum_output":          cum_output,
        "cur_payment":         cur_payment,
        "cum_payment":         cum_payment,
        "monthly_release":     monthly_release,
        "cum_release":         cum_release,
        "total_staff":         total_staff,
        "unknown_count":       unknown_count,
        "tracked_count":       tracked_count,
        "threshold":           threshold,
        # 风险判定
        "risk_flags":          risk_flags,
        "highest_level":       _get_highest_level(risk_flags),
    }

    ref = put_heavy_payload("risk_result", result)

    _LOGGER.info(
        "rule_engine_completed project=%s risk_count=%s highest=%s",
        meta.get("项目名称", "unknown"),
        len(risk_flags),
        result["highest_level"],
    )

    return {"risk_result": result, "risk_result_ref": ref}


def _get_highest_level(flags: list[dict]) -> str:
    """从所有已触发的 risk_flags 中取最高等级。"""
    order = {"重度": 3, "中度": 2, "轻度": 1}
    if not flags:
        return "无风险"
    return max(flags, key=lambda f: order.get(f.get("level", ""), 0))["level"]
