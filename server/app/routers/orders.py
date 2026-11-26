from fastapi import APIRouter, HTTPException

router = APIRouter()


@router.get("")
def list_orders():
    raise HTTPException(status_code=501, detail="not implemented")


@router.post("")
def create_order():
    raise HTTPException(status_code=501, detail="not implemented")
