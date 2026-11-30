from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.deps import get_current_user
from app.methodology.v1 import CURRENT_METHOD_VERSION, get_methodology
from app.models import User
from app.schemas.evidence import MethodologyOut

router = APIRouter(prefix="/methodology", tags=["methodology"])


@router.get("", response_model=MethodologyOut)
def read_methodology(_: User = Depends(get_current_user)) -> MethodologyOut:
    return MethodologyOut.model_validate(get_methodology(CURRENT_METHOD_VERSION))
