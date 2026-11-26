from fastapi import APIRouter, HTTPException

router = APIRouter()


@router.post("")
def create_settlement():
    raise HTTPException(status_code=501, detail="not implemented")
