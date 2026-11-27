from sqlalchemy import select

from core.queueing import submit, result
from core.records import get, insert, need, scan, update
from domain.sculpture_bands_model import sculpture_bands
from domain.sight_cells_model import sight_cells
from domain.shadow_plans_model import shadow_plans
from domain.light_handoffs_model import light_handoffs


def record_beam(conn, user, data):
    from domain.plot_checks import record_beam
    return record_beam(conn,data)


def protect_station(conn, user, data):
    from domain.plot_checks import protect_station
    return protect_station(conn,data.code)


def plan_retests(conn, user, data):
    from domain.retest_orders_service import create_plan
    return create_plan(conn, user, data)


def rank_retests(conn, user, data):
    from domain.retest_orders_service import create_plan
    return create_plan(conn, user, data)


def claim_retest(conn, user, data, idempotency_key=None):
    from domain.retest_orders_service import claim_order
    return claim_order(conn, user, data, idempotency_key)


def record_retest(conn, user, data):
    from domain.retest_orders_service import record_measurement
    return record_measurement(conn, user, data)


def return_retest(conn, user, data):
    from domain.retest_orders_service import return_order
    return return_order(conn, user, data)


def rerank_retests(conn, user, data):
    from domain.retest_orders_service import rerank
    return rerank(conn, user, data)


def retest_board(conn, band=None, code=None):
    from domain.retest_orders_service import board
    return board(conn, band, code)


submit_claim = claim_retest
claim_next_retest = claim_retest
dispatch_retest = plan_retests
record_retest_result = record_retest
save_retest = record_retest
return_retest_order = return_retest
hand_back_retest = return_retest
