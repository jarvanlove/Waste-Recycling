from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.routers import orders, prices, settlements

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
app.include_router(settlements.router, prefix="/api/settlements", tags=["settlements"])


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
