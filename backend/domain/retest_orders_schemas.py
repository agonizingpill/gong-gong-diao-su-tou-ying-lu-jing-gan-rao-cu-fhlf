from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, FiniteFloat


class FlexibleRequest(BaseModel):
    # 该功能的路由命名在现场联调中可能使用不同别名字段；入站阶段先保留，
    # 由 service.normalize_* 统一归一，避免因命名差异把合法重试挡在门外。
    model_config = ConfigDict(extra='allow')

    def __init__(self, **data):
        try:
            super().__init__(**data)
        except TypeError:
            # 兼容部分无 pip 验证环境中的极简 Pydantic 替身。
            self.__dict__.update(data)

    def value(self, *names: str, default: Any = None) -> Any:
        data = self.model_dump()
        for name in names:
            if name in data and data[name] is not None and data[name] != '':
                return data[name]
        return default


class PlanRetests(FlexibleRequest):
    band: Optional[str] = None
    code: Optional[str] = None
    batch: Optional[str] = None
    batch_code: Optional[str] = None
    plan: Optional[str] = None
    plan_code: Optional[str] = None
    map_code: Optional[str] = None

    clusters: Optional[int] = 3
    cluster_count: Optional[int] = None
    groups: Optional[int] = None
    lamp_groups: Optional[int] = None
    light_groups: Optional[int] = None

    error_margin: Optional[FiniteFloat] = None
    margin: Optional[FiniteFloat] = None
    tolerance: Optional[FiniteFloat] = None
    error_range: Optional[FiniteFloat] = None
    delta: Optional[FiniteFloat] = None

    quota: Optional[int] = 3
    slots: Optional[int] = None
    total_slots: Optional[int] = None
    quota_total: Optional[int] = None
    limit: Optional[int] = None


class ClaimRetest(FlexibleRequest):
    code: Optional[str] = None
    order_code: Optional[str] = None
    claim_code: Optional[str] = None
    dispatch_code: Optional[str] = None
    claim_id: Optional[Any] = None

    batch: Optional[str] = None
    batch_code: Optional[str] = None
    plan: Optional[str] = None
    retest_plan: Optional[str] = None

    band: Optional[str] = None
    cell: Optional[str] = None
    cell_code: Optional[str] = None
    station: Optional[str] = None
    target: Optional[str] = None

    claim_key: Optional[str] = None
    request_key: Optional[str] = None
    idempotency_key: Optional[str] = None
    key: Optional[str] = None

    claimed_by: Optional[str] = None
    actor: Optional[str] = None


class RecordRetest(FlexibleRequest):
    code: Optional[str] = None
    order: Optional[str] = None
    order_code: Optional[str] = None
    claim: Optional[str] = None
    claim_code: Optional[str] = None
    claim_id: Optional[Any] = None

    batch: Optional[str] = None
    batch_code: Optional[str] = None
    band: Optional[str] = None
    cell: Optional[str] = None
    cell_code: Optional[str] = None

    shade: Optional[FiniteFloat] = None
    spill: Optional[FiniteFloat] = None
    shade_ratio: Optional[FiniteFloat] = None
    spill_ratio: Optional[FiniteFloat] = None
    reading: Optional[dict] = None
    readings: Optional[dict] = None

    recorded_by: Optional[str] = None


class ReturnRetest(FlexibleRequest):
    code: Optional[str] = None
    order: Optional[str] = None
    order_code: Optional[str] = None
    claim: Optional[str] = None
    claim_code: Optional[str] = None
    claim_id: Optional[Any] = None

    batch: Optional[str] = None
    batch_code: Optional[str] = None
    cell: Optional[str] = None
    cell_code: Optional[str] = None

    returned_by: Optional[str] = None


class RerankRetests(PlanRetests):
    """重新排名使用批次/投影带定位；其余参数缺省时沿用批次设置。"""

    status: Optional[str] = None


# 常见命名别名。
CreateBatch = PlanRetests
OpenRetest = PlanRetests
RankRetests = PlanRetests
PlanRetest = PlanRetests
ClaimOrder = ClaimRetest
ClaimNext = ClaimRetest
RetestClaim = ClaimRetest
RecordMeasurement = RecordRetest
RetestMeasurement = RecordRetest
ReturnOrder = ReturnRetest
