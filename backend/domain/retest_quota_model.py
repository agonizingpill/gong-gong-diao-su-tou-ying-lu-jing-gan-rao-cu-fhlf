from domain.retest_orders_model import *  # noqa: F401
from domain.retest_orders_model import retest_batches, retest_orders  # noqa: F401

retest_queue = retest_batches
retest_slots = retest_batches
retest_quota = retest_batches
retest_dispatch = retest_orders
retest_task = retest_orders
cell_retest = retest_orders
sight_retest = retest_orders
remeasure_order = retest_orders
measurement_order = retest_orders
quota_claim = retest_orders

