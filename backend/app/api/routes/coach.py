from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.rate_limit import check_rate_limit
from app.db.session import get_db
from app.models import User
from app.schemas.coach import (
    ChatSessionOut,
    CoachReplyOut,
    CoachStartersOut,
    SendMessageInput,
    ToolCallLogOut,
)
from app.services.ai import service
from app.services.ai.fallback import STARTERS

router = APIRouter(prefix="/coach", tags=["coach"])


@router.get("/starters", response_model=CoachStartersOut)
def starters(_: User = Depends(get_current_user)) -> CoachStartersOut:
    return CoachStartersOut(starters=STARTERS)


@router.post("/sessions", response_model=ChatSessionOut, status_code=201)
def create_session(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> ChatSessionOut:
    return service.create_session(db, user)


@router.get("/sessions", response_model=list[ChatSessionOut])
def list_sessions(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[ChatSessionOut]:
    return service.list_sessions(db, user)


@router.get("/sessions/{session_id}", response_model=ChatSessionOut)
def get_session(
    session_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChatSessionOut:
    session = service.get_session(db, user, session_id)
    return service._session_out(session)


@router.delete("/sessions/{session_id}", status_code=204)
def delete_session(
    session_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    service.delete_session(db, user, session_id)
    return Response(status_code=204)


@router.get("/sessions/{session_id}/tool-calls", response_model=list[ToolCallLogOut])
def session_tool_calls(
    session_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ToolCallLogOut]:
    return service.list_session_tool_calls(db, user, session_id)


@router.post("/sessions/{session_id}/messages", response_model=CoachReplyOut)
async def send_message(
    session_id: str,
    payload: SendMessageInput,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CoachReplyOut:
    check_rate_limit(user.id, "coach", settings.ai_rate_limit_per_hour)
    return await run_in_threadpool(service.send_message, db, user, session_id, payload.content)
