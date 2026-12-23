from fastapi import Depends, FastAPI
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

import logging

# 对抗审查 F9：httpx INFO 会记录完整 URL——code2session 的 AppSecret/code 在查询串里，
# 提级到 WARNING 保证凭据不进日志（业务日志本就只记 errcode）
logging.getLogger("httpx").setLevel(logging.WARNING)

from app.config import get_settings
from app.deps import require_admin
from app.routers import addresses, admin_auth, admin_orders, agent, auth, categories, credits, inventory, ledger, llm, mixed_batches, notify, orders, prices, sales, settlements, site, user_profile

app = FastAPI(title="waste-recycling")


def _json_safe(value):
    """422 错误体里的非有限浮点（如 1e400→inf）不可 JSON 序列化，替换为字符串。"""
    import math

    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, dict):
        return {k: _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    return value


@app.exception_handler(RequestValidationError)
async def request_validation_handler(request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": jsonable_encoder(_json_safe(exc.errors()))})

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
app.include_router(addresses.router, prefix="/api/addresses", tags=["addresses"])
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
app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(admin_auth.router, prefix="/api/admin/auth", tags=["admin-auth"])
app.include_router(user_profile.router, prefix="/api/user", tags=["user"])
app.include_router(
    llm.router,
    prefix="/api/admin/llm",
    tags=["llm"],
    dependencies=[Depends(require_admin)],
)
app.include_router(
    inventory.router,
    prefix="/api/inventory",
    tags=["inventory"],
    dependencies=[Depends(require_admin)],
)
app.include_router(site.router, prefix="/api/site", tags=["site"])
app.include_router(notify.router, prefix="/api/notify", tags=["notify"])
app.include_router(credits.user_router, prefix="/api/credits", tags=["credits"])
app.include_router(
    credits.admin_router,
    prefix="/api/admin/credits",
    tags=["admin-credits"],
    dependencies=[Depends(require_admin)],
)
app.include_router(
    mixed_batches.router,
    prefix="/api/admin/mixed-batches",
    tags=["mixed-batches"],
    dependencies=[Depends(require_admin)],
)
app.include_router(
    categories.router,
    prefix="/api/categories",
    tags=["categories"],
    dependencies=[Depends(require_admin)],
)
app.include_router(
    admin_orders.router,
    prefix="/api/admin/orders",
    tags=["admin-orders"],
    dependencies=[Depends(require_admin)],
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
