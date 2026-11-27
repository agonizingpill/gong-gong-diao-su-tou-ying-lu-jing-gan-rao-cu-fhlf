from domain.retest_orders_service import *  # noqa: F401
from domain.retest_orders_service import (  # noqa: F401
    board,
    claim_next,
    claim_order,
    create_plan,
    plan_retests,
    record_measurement,
    record_retest,
    rerank,
    return_order,
)

claim_claim = claim_order
create_claim = claim_order
open_claims = create_plan
rank_claims = create_plan
record_claim = record_measurement
return_claim = return_order
