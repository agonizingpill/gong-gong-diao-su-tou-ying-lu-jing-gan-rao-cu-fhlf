from domain.retest_orders_service import *  # noqa: F401
from domain.retest_orders_service import (
    board, claim_next, claim_order, create_plan, record_measurement,
    rerank, return_order,
)  # noqa: F401

plan = create_plan
claim = claim_order
record = record_measurement
return_back = return_order
