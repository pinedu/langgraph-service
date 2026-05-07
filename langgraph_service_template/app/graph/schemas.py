from typing import Literal

from pydantic import BaseModel, Field


class IntentRouteModel(BaseModel):
    intent: Literal["respond", "agent", "report"] = Field(
        description=(
            "普通回答走 respond，深挖/工具化问题走 agent，"
            "生成农民工工资合规分析报告走 report"
        )
    )
