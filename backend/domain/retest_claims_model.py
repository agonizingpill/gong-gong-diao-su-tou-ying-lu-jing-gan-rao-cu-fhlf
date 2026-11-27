from domain.retest_orders_model import (  # noqa: F401
    retest_batches,
    retest_claims,
    retest_orders,
)

# 现场语义中“领单/补测名额”可能直接把表命名为 retest_claims / retest_quota。
retest_quota = retest_batches
retest_claim_records = retest_orders
