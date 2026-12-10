"""Version 1 API router aggregation."""

from fastapi import APIRouter

from app.api.v1.auth import router as auth_router
from app.api.v1.automation import router as automation_router
from app.api.v1.catalog import router as catalog_router
from app.api.v1.crm import router as crm_router
from app.api.v1.enterprise import router as enterprise_router
from app.api.v1.finance import router as finance_router
from app.api.v1.intelligence import router as intelligence_router
from app.api.v1.inventory import router as inventory_router
from app.api.v1.pos import router as pos_router
from app.api.v1.procurement import router as procurement_router
from app.api.v1.sales import router as sales_router
from app.api.v1.stores import router as stores_router
from app.api.v1.workforce import router as workforce_router

api_v1_router = APIRouter()
api_v1_router.include_router(auth_router)
api_v1_router.include_router(stores_router)
api_v1_router.include_router(catalog_router)
api_v1_router.include_router(inventory_router)
api_v1_router.include_router(pos_router)
api_v1_router.include_router(crm_router)
api_v1_router.include_router(procurement_router)
api_v1_router.include_router(sales_router)
api_v1_router.include_router(workforce_router)
api_v1_router.include_router(finance_router)
api_v1_router.include_router(intelligence_router)
api_v1_router.include_router(automation_router)
api_v1_router.include_router(enterprise_router)
