import uuid

from fastapi import APIRouter, status
from sqlalchemy import func, select

from app.deps import CurrentUser, DbSession
from app.errors import Conflict
from app.models import Business, Post
from app.schemas import BusinessIn, BusinessOut, BusinessUpdate
from app.services.access import get_business

router = APIRouter(prefix="/businesses", tags=["businesses"])


@router.get("", response_model=list[BusinessOut])
def list_businesses(db: DbSession, user: CurrentUser) -> list[Business]:
    return list(
        db.scalars(select(Business).where(Business.owner_id == user.id).order_by(Business.created_at))
    )


@router.post("", response_model=BusinessOut, status_code=status.HTTP_201_CREATED)
def create_business(body: BusinessIn, db: DbSession, user: CurrentUser) -> Business:
    biz = Business(owner_id=user.id, **body.model_dump())
    db.add(biz)
    db.commit()
    db.refresh(biz)
    return biz


@router.get("/{business_id}", response_model=BusinessOut)
def get_one(business_id: uuid.UUID, db: DbSession, user: CurrentUser) -> Business:
    return get_business(db, user, business_id)


@router.patch("/{business_id}", response_model=BusinessOut)
def update_business(
    business_id: uuid.UUID, body: BusinessUpdate, db: DbSession, user: CurrentUser
) -> Business:
    biz = get_business(db, user, business_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(biz, k, v)
    db.commit()
    db.refresh(biz)
    return biz


@router.delete("/{business_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_business(business_id: uuid.UUID, db: DbSession, user: CurrentUser) -> None:
    biz = get_business(db, user, business_id)
    if db.scalar(select(func.count()).select_from(Post).where(Post.business_id == biz.id)):
        raise Conflict("BUSINESS_HAS_POSTS", "Delete or archive this business's posts first")
    db.delete(biz)
    db.commit()
