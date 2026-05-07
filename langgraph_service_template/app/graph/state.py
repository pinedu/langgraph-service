from typing import Annotated, Literal

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages
from typing_extensions import TypedDict


Intent = Literal["respond", "agent", "report"]


class FileItem(TypedDict, total=False):
    name: str
    url: str
    type: str
    extension: str
    content_type: str
    content: str


class RiskFlag(TypedDict, total=False):
    rule: str          # A / B / C / D / E
    level: str         # 轻度 / 中度 / 重度
    type: str          # 合规风险 / 劳资纠纷风险 / 欠薪风险
    detail: list       # 超付或欠付人员明细
    unknown_ratio: float


class RiskResult(TypedDict, total=False):
    payment_ratio: float        # 拨付率
    account_balance: float      # 专户余额
    unknown_ratio: float        # 未知人员占比
    overpay_count: int
    underpay_count: int
    overpay_amount: float
    underpay_amount: float
    review_cycle_days: int      # 审定周期（天）
    risk_flags: list            # list[RiskFlag]


class TemplateGraphState(TypedDict, total=False):
    thread_id: str
    query: str
    messages: Annotated[list[AnyMessage], add_messages]
    memory_context: str
    memory_summary: str
    uploaded_files: list[FileItem]

    # ── 文件摄入 ──
    ingest_payload_ref: str
    ingest_payload_summary: str
    txt_contents: list[str]
    csv_contents: list[str]
    md_contents: list[str]
    document_ocr_contents: list[str]
    image_ocr_contents: list[str]
    aggregated_text_ref: str
    aggregated_text_summary: str
    aggregated_text: str
    file_summary: str

    # ── 薪莫愁业务输入 ──
    project_meta: dict          # 项目名称、报告截止日期、合同约定拨付率阈值
    finance_data: dict          # 资金类数据（产值、拨付、发放金额等）
    personnel_data: dict        # 人员类数据（实名制总人数、未知人员数量等）
    salary_data: list           # 工资册明细：[{"姓名":..,"应发":..,"实发":..}, ...]

    # ── 规则引擎输出 ──
    risk_result: dict           # RiskResult 结构
    risk_result_ref: str        # heavy_state 持久化 key

    # ── 路由与输出 ──
    intent: Intent
    answer_ref: str
    answer_summary: str
    final_answer: str
    agent_output: str
    errors: list[str]
