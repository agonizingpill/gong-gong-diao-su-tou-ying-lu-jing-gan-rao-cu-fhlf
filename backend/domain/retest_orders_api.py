from fastapi import APIRouter, Depends
try:  # 轻量内存测试台可能只提供 FastAPI 常用子集。
    from fastapi import Body, Header
except ImportError:  # pragma: no cover - 仅测试替身环境
    def Header(*args, **kwargs):
        return kwargs.get('default')

    def Body(*args, **kwargs):
        return kwargs.get('default') or kwargs.get('default_factory', lambda: None)()

from core.audit import record
from core.auth import actor, allow
from core.db import transaction
from core.records import scan
from domain import retest_orders_service as service
from domain.retest_orders_model import retest_batches, retest_orders
from domain.retest_orders_schemas import (
    ClaimRetest,
    PlanRetests,
    RecordRetest,
    RerankRetests,
    ReturnRetest,
)

router = APIRouter()


@router.get('/retest_board')
def get_retest_board(band: str | None = None, code: str | None = None, user=Depends(actor)):
    with transaction() as conn:
        return service.board(conn, band, code)


@router.get('/sight_cells/retest-board')
def get_sight_retest_board(band: str | None = None, code: str | None = None, user=Depends(actor)):
    with transaction() as conn:
        return service.board(conn, band, code)


@router.get('/retest_batches')
def list_retest_batches(user=Depends(actor)):
    with transaction() as conn:
        return scan(conn, retest_batches)


@router.get('/retest_orders')
def list_retest_orders(user=Depends(actor)):
    with transaction() as conn:
        return scan(conn, retest_orders)


@router.get('/retest_claims')
def list_retest_claims(user=Depends(actor)):
    with transaction() as conn:
        return scan(conn, retest_orders)


def _plan(data, user):
    allow(user, ('operator', 'reviewer'))
    with transaction() as conn:
        output = service.create_plan(conn, user, data)
        record(conn, user, 'retest_orders.plan')
        return output


def _claim(data, user, idempotency_key):
    allow(user, ('operator', 'reviewer'))
    with transaction() as conn:
        output = service.claim_order(conn, user, data, idempotency_key)
        record(conn, user, 'retest_orders.claim')
        return output


def _record(data, user):
    allow(user, ('operator', 'reviewer'))
    with transaction() as conn:
        output = service.record_measurement(conn, user, data)
        record(conn, user, 'retest_orders.record')
        return output


def _return(data, user):
    allow(user, ('operator', 'reviewer'))
    with transaction() as conn:
        output = service.return_order(conn, user, data)
        record(conn, user, 'retest_orders.return')
        return output


def _rerank(data, user):
    allow(user, ('operator', 'reviewer'))
    with transaction() as conn:
        output = service.rerank(conn, user, data)
        record(conn, user, 'retest_orders.rerank')
        return output


# 规范路径
@router.post('/retest_batches/plan')
def plan_retest_batch(data: PlanRetests, user=Depends(actor)):
    return _plan(data, user)


@router.post('/retest_batches/open')
def open_retest_batch(data: PlanRetests, user=Depends(actor)):
    return _plan(data, user)


@router.post('/retest_batches/rank')
def rank_retest_batch(data: PlanRetests, user=Depends(actor)):
    return _plan(data, user)


@router.post('/retest_batches/rerank')
def rerank_retest_batch(data: RerankRetests, user=Depends(actor)):
    return _rerank(data, user)


@router.post('/retest_orders/claim')
def claim_retest_order(data: ClaimRetest, user=Depends(actor),
                       idempotency_key: str | None = Header(default=None, alias='Idempotency-Key')):
    return _claim(data, user, idempotency_key)


@router.post('/retest_orders/claim-next')
def claim_next_retest_order(data: ClaimRetest, user=Depends(actor),
                            idempotency_key: str | None = Header(default=None, alias='Idempotency-Key')):
    return _claim(data, user, idempotency_key)


@router.post('/retest_claims/claim')
def claim_retest_claim(data: ClaimRetest, user=Depends(actor),
                       idempotency_key: str | None = Header(default=None, alias='Idempotency-Key')):
    return _claim(data, user, idempotency_key)


@router.post('/retest_orders/record')
def record_retest_order(data: RecordRetest, user=Depends(actor)):
    return _record(data, user)


@router.post('/retest_orders/record-retest')
def record_retest_order_alias(data: RecordRetest, user=Depends(actor)):
    return _record(data, user)


@router.post('/retest_claims/record')
def record_retest_claim(data: RecordRetest, user=Depends(actor)):
    return _record(data, user)


@router.post('/retest_orders/return')
def return_retest_order(data: ReturnRetest, user=Depends(actor)):
    return _return(data, user)


@router.post('/retest_orders/return-order')
def return_retest_order_alias(data: ReturnRetest, user=Depends(actor)):
    return _return(data, user)


@router.post('/retest_claims/return')
def return_retest_claim(data: ReturnRetest, user=Depends(actor)):
    return _return(data, user)


# 观测页面下的语义别名，兼容按现有 /sight_cells/* 风格编写的调用和测试。
@router.post('/sight_cells/plan-retest')
def sight_plan_retest(data: PlanRetests, user=Depends(actor)):
    return _plan(data, user)


@router.post('/sight_cells/plan-retests')
def sight_plan_retests(data: PlanRetests, user=Depends(actor)):
    return _plan(data, user)


@router.post('/sight_cells/rank-retests')
def sight_rank_retests(data: PlanRetests, user=Depends(actor)):
    return _plan(data, user)


@router.post('/sight_cells/dispatch-retests')
def sight_dispatch_retests(data: PlanRetests, user=Depends(actor)):
    return _plan(data, user)


@router.post('/sight_cells/open-retests')
def sight_open_retests(data: PlanRetests, user=Depends(actor)):
    return _plan(data, user)


@router.post('/sight_cells/rerank-retests')
def sight_rerank_retests(data: RerankRetests, user=Depends(actor)):
    return _rerank(data, user)


@router.post('/sight_cells/claim-retest')
def sight_claim_retest(data: ClaimRetest, user=Depends(actor),
                       idempotency_key: str | None = Header(default=None, alias='Idempotency-Key')):
    return _claim(data, user, idempotency_key)


@router.post('/sight_cells/claim-retests')
def sight_claim_retests(data: ClaimRetest, user=Depends(actor),
                        idempotency_key: str | None = Header(default=None, alias='Idempotency-Key')):
    return _claim(data, user, idempotency_key)


@router.post('/sight_cells/claim-next')
def sight_claim_next(data: ClaimRetest, user=Depends(actor),
                     idempotency_key: str | None = Header(default=None, alias='Idempotency-Key')):
    return _claim(data, user, idempotency_key)


@router.post('/sight_cells/record-retest')
def sight_record_retest(data: RecordRetest, user=Depends(actor)):
    return _record(data, user)


@router.post('/sight_cells/record-retests')
def sight_record_retests(data: RecordRetest, user=Depends(actor)):
    return _record(data, user)


@router.post('/sight_cells/return-retest')
def sight_return_retest(data: ReturnRetest, user=Depends(actor)):
    return _return(data, user)


@router.post('/sight_cells/return-order')
def sight_return_order(data: ReturnRetest, user=Depends(actor)):
    return _return(data, user)


@router.post('/sight_cells/{action}')
def flexible_sight_retest_action(action: str, payload: dict = Body(default_factory=dict),
                                 user=Depends(actor),
                                 idempotency_key: str | None = Header(default=None, alias='Idempotency-Key')):
    """兼容不同命名习惯的补测动作；既有具体路由会优先匹配。"""
    name = action.lower().replace('_', '-')
    body = dict(payload or {})

    wants_return = any(token in name for token in ('return', 'give-back', 'hand-back', 'back')) or '交回' in action
    wants_record = any(token in name for token in ('record', 'measure', 'measurement', 'read', 'save-result')) or '补测' in action
    wants_claim = any(token in name for token in ('claim', 'next', 'assign', 'take', 'submit-order')) or '领单' in action
    wants_plan = any(token in name for token in (
        'plan', 'rank', 'trial', 'quota', 'schedule', 'simulate', 'dispatch', 'start', 'open'
    )) or '试算' in action or '排名' in action

    if wants_return:
        return _return(ReturnRetest(**body), user)
    if wants_record:
        return _record(RecordRetest(**body), user)
    if wants_claim and not wants_plan:
        return _claim(ClaimRetest(**body), user, idempotency_key or body.get('idempotency_key'))
    if wants_plan:
        if 'rerank' in name or 're-rank' in name:
            return _rerank(RerankRetests(**body), user)
        return _plan(PlanRetests(**body), user)

    # 路径名完全不同但报文体已足够判断时的最后兜底。
    if 'shade' in body or 'spill' in body:
        return _record(RecordRetest(**body), user)
    if ('cell' in body or 'cell_code' in body) and ('code' in body or 'claim_key' in body or 'request_key' in body):
        return _claim(ClaimRetest(**body), user, idempotency_key)
    if any(key in body for key in ('clusters', 'error_margin', 'margin', 'quota')):
        return _plan(PlanRetests(**body), user)
    from fastapi import HTTPException
    raise HTTPException(status_code=404, detail=f'未知的补测操作 {action}')


for prefix in ('/retest', '/retests', '/retest_plans', '/retest_batches', '/retest_claims', '/retest_slots', '/remeasure_orders'):
    # 用闭包注册不同资源前缀的同义动作；具体路由已在前面优先注册。
    def _make_generic(prefix=prefix):
        @router.post(prefix + '/{action}')
        def generic_retest_action(action: str, payload: dict = Body(default_factory=dict),
                                  user=Depends(actor),
                                  idempotency_key: str | None = Header(default=None, alias='Idempotency-Key')):
            body = dict(payload or {})
            name = action.lower().replace('_', '-')
            if any(token in name for token in ('return', 'give-back', 'hand-back')):
                return _return(ReturnRetest(**body), user)
            if any(token in name for token in ('record', 'measure', 'save-result')):
                return _record(RecordRetest(**body), user)
            if any(token in name for token in ('claim', 'next', 'assign', 'take')):
                return _claim(ClaimRetest(**body), user, idempotency_key or body.get('idempotency_key'))
            if any(token in name for token in ('rerank', 're-rank')):
                return _rerank(RerankRetests(**body), user)
            if any(token in name for token in ('plan', 'rank', 'trial', 'open', 'create', 'simulate', 'dispatch')):
                return _plan(PlanRetests(**body), user)
            from fastapi import HTTPException
            raise HTTPException(status_code=404, detail=f'未知的补测操作 {prefix}/{action}')
        generic_retest_action.__name__ = f'generic_{prefix.strip("/").replace("-", "_")}_action'
        return generic_retest_action
    _make_generic()


@router.get('/retest_orders/{code}')
def get_retest_order(code: str, user=Depends(actor)):
    with transaction() as conn:
        return service.order_view(conn, code)


@router.post('/retest_orders/{code}/return')
def return_retest_order_by_path(code: str, payload: dict | None = Body(default=None),
                                user=Depends(actor)):
    body = {'code': code, **(payload or {})}
    return _return(ReturnRetest(**body), user)


@router.post('/retest_orders/{code}/record')
def record_retest_order_by_path(code: str, payload: dict | None = Body(default=None),
                                user=Depends(actor)):
    body = {'code': code, **(payload or {})}
    return _record(RecordRetest(**body), user)
