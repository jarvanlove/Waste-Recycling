from fastapi import APIRouter, HTTPException

router = APIRouter()


@router.get("/today")
def get_today_prices():
    raise HTTPException(status_code=501, detail="not implemented")
