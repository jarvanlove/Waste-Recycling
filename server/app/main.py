from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.deps import require_admin
from app.routers import admin_orders, agent, ledger, orders, prices, sales, settlements

app = FastAPI(title="waste-recycling")

settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(prices.router, prefix="/api/prices", tags=["prices"])
app.include_router(orders.router, prefix="/api/orders", tags=["orders"])
app.include_router(
    settlements.router,
    prefix="/api/settlements",
    tags=["settlements"],
    dependencies=[Depends(require_admin)],
)
app.include_router(
    sales.router,
    prefix="/api/sales",
    tags=["sales"],
    dependencies=[Depends(require_admin)],
)
app.include_router(
    ledger.router,
    prefix="/api/ledger",
    tags=["ledger"],
    dependencies=[Depends(require_admin)],
)
app.include_router(agent.router, prefix="/api/agent", tags=["agent"])
app.include_router(
    admin_orders.router,
    prefix="/api/admin/orders",
    tags=["admin-orders"],
    dependencies=[Depends(require_admin)],
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
