from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.models.entities import User
from app.schemas import ProfileIn, ProfileOut

router = APIRouter()


@router.get("/profile", response_model=ProfileOut)
def get_profile(user: User = Depends(get_current_user)) -> ProfileOut:
    return ProfileOut(id=user.id, nickname=user.nickname, phone=user.phone)


@router.put("/profile", response_model=ProfileOut)
def put_profile(payload: ProfileIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> ProfileOut:
    # 显式给字段即覆盖（允许把昵称改短或换手机号）；未传字段保持原值
    data = payload.model_dump(exclude_unset=True)
    if "nickname" in data:
        user.nickname = data["nickname"]
    if "phone" in data:
        user.phone = data["phone"]
    db.commit()
    return ProfileOut(id=user.id, nickname=user.nickname, phone=user.phone)
