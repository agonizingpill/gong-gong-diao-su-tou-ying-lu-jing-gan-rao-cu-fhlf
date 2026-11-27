from domain.sculpture_bands_api import router as sculpture_bands
from domain.sight_cells_api import router as sight_cells
from domain.shadow_plans_api import router as shadow_plans
from domain.light_handoffs_api import router as light_handoffs
from domain.retest_orders_api import router as retest_orders

routers = (sculpture_bands, sight_cells, shadow_plans, light_handoffs, retest_orders,)
