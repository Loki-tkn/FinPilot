from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models import User
from app.schemas.product import ProductOut
from app.services.purchase import service

router = APIRouter(prefix="/products", tags=["products"])


@router.get("", response_model=list[ProductOut])
def list_products(
    _: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[ProductOut]:
    return service.list_products(db)


@router.get("/{product_id}", response_model=ProductOut)
def get_product(
    product_id: str,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProductOut:
    return service.get_product(db, product_id)
