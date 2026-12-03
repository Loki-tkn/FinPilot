"""Coach sessions: 2-step Gemini orchestration, evidence verification, and tool-call audit log."""

from __future__ import annotations

import json
import logging
import time
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import gemini_client
from app.core.config import settings
from app.core.errors import AppError
from app.db.base import utcnow
from app.models import ChatMessage, ChatSession, Product, ToolCall, User
from app.schemas.coach import (
    ChatMessageOut,
    ChatSessionOut,
    CoachReplyOut,
    ToolCallLogOut,
)
from app.schemas.evidence import Evidence, VerificationSummary
from app.services.ai import fallback
from app.services.ai.purchase_intent import detect_purchase_intent
from app.services.ai.tools import TOOL_DECLARATIONS, execute_tool_with_evidence
from app.services.ai.verifier import build_slot_map, verify_and_render

logger = logging.getLogger("finpilot.coach")

MAX_TOOL_ROUNDS = 4
MAX_RESULT_JSON_CHARS = 16_000

TOOL_STEP_SYSTEM_INSTRUCTION = """Bạn là FinPilot Coach – trợ lý tài chính cá nhân cho người dùng Việt Nam.
Ở bước thu thập dữ liệu này:
- Mọi con số về số dư, thu nhập, chi tiêu, mục tiêu và mô phỏng mua hàng PHẢI lấy từ các công cụ được cung cấp.
- Khi người dùng hỏi "có nên mua", BẮT BUỘC phải gọi công cụ simulate_purchase trước khi kết luận.
- Bạn không có quyền truy cập trực tiếp cơ sở dữ liệu, không được yêu cầu thông tin định danh, số tài khoản, mật khẩu.
- Sau khi đã gọi đủ công cụ cần thiết, hãy tóm tắt ngắn gọn ý chính cần trả lời."""

WRITER_STEP_SYSTEM_INSTRUCTION = """Bạn là FinPilot Coach – bộ phận diễn giải câu trả lời từ danh sách Evidence.
QUY TẮC BẮT BUỘC:
1. Chỉ trả về MỘT JSON object hợp lệ có dạng:
   {"answer": "...", "usedEvidence": ["E1", "E2"], "caveats": ["..."]}
2. MỌI con số trong "answer" (tiền, phần trăm, số tháng, số lượng, điểm) PHẢI viết dưới dạng placeholder [[E1]], [[E2]]... tương ứng với id trong danh sách Evidence được cung cấp. TUYỆT ĐỐI KHÔNG tự viết con số bằng chữ số vào trong "answer".
3. Không bịa đặt id ngoài danh sách Evidence.
4. Trả lời bằng tiếng Việt, ngắn gọn (tối đa ~220 từ), dùng bullet khi liệt kê, nêu rõ đây là gợi ý tham khảo chứ không phải lời khuyên đầu tư."""


def _writer_generation_config() -> dict[str, Any]:
    """JSON writer config. Gemini 2.5 "thinking" tokens count against maxOutputTokens, which
    truncated the JSON (-> invalid_json -> blocked). Flash models can disable thinking; other
    models get a larger budget."""
    config: dict[str, Any] = {
        "temperature": 0.2,
        "maxOutputTokens": max(settings.ai_max_output_tokens, 2048),
        "responseMimeType": "application/json",
    }
    if "flash" in settings.gemini_model:
        config["thinkingConfig"] = {"thinkingBudget": 0}
    return config


_FALLBACK_REASON_CAVEATS = {
    "verifier_blocked": "Câu trả lời AI chứa số liệu không có căn cứ nên đã bị chặn; nội dung dưới đây được tính trực tiếp từ dữ liệu của bạn.",
    "invalid_json": "Câu trả lời AI không đúng định dạng nên đã bị chặn; nội dung dưới đây được tính trực tiếp từ dữ liệu của bạn.",
    "unknown_evidence_slots": "Câu trả lời AI trích dẫn căn cứ không tồn tại nên đã bị chặn; nội dung dưới đây được tính trực tiếp từ dữ liệu của bạn.",
    "missing_simulate_purchase": "AI chưa chạy mô phỏng mua hàng nên câu trả lời đã bị chặn; kết quả dưới đây dùng mô phỏng của hệ thống.",
}


class _VerificationBlocked(Exception):
    def __init__(self, reason: str, message: str) -> None:
        super().__init__(message)
        self.reason = reason


def _message_out(message: ChatMessage) -> ChatMessageOut:
    verification = (
        VerificationSummary.model_validate(message.verification)
        if message.verification
        else None
    )
    evidence = [Evidence.model_validate(item) for item in (message.evidence or [])]
    return ChatMessageOut(
        id=message.id,
        role=message.role,  # type: ignore[arg-type]
        content=message.content,
        created_at=message.created_at.isoformat(),
        suggestions=list(message.suggestions or []),
        evidence=evidence,
        caveats=list(message.caveats or []),
        verification=verification,
        mode=message.mode,  # type: ignore[arg-type]
    )


def _session_out(session: ChatSession) -> ChatSessionOut:
    return ChatSessionOut(
        id=session.id,
        title=session.title,
        messages=[_message_out(message) for message in session.messages],
        created_at=session.created_at.isoformat(),
        updated_at=session.updated_at.isoformat(),
    )


def get_session(db: Session, user: User, session_id: str) -> ChatSession:
    session = db.scalar(
        select(ChatSession).where(
            ChatSession.id == session_id, ChatSession.user_id == user.id
        )
    )
    if not session:
        raise AppError("Không tìm thấy cuộc trò chuyện.", 404)
    return session


def _persist_tool_logs(
    db: Session, message_id: str, tool_logs: list[dict[str, Any]]
) -> None:
    for entry in tool_logs:
        db.add(
            ToolCall(
                message_id=message_id,
                tool_name=entry["tool_name"],
                args_json=entry["args_json"],
                result_json=entry["result_json"],
                truncated=bool(entry["truncated"]),
                evidence_ids=list(entry["evidence_ids"]),
                duration_ms=int(entry["duration_ms"]),
            )
        )


def create_session(db: Session, user: User) -> ChatSessionOut:
    content, suggestions, used_ev, caveats, verification, tool_logs = (
        fallback.welcome_with_evidence(db, user)
    )
    session = ChatSession(user_id=user.id, title="Cuộc trò chuyện mới")
    db.add(session)
    db.flush()
    welcome_msg = ChatMessage(
        session_id=session.id,
        role="assistant",
        content=content,
        suggestions=suggestions,
        evidence=[ev.model_dump(by_alias=True) for ev in used_ev],
        caveats=caveats,
        verification=verification.model_dump(by_alias=True),
        mode="fallback",
    )
    db.add(welcome_msg)
    db.flush()
    _persist_tool_logs(db, welcome_msg.id, tool_logs)
    db.commit()
    db.refresh(session)
    return _session_out(session)


def list_sessions(db: Session, user: User) -> list[ChatSessionOut]:
    rows = db.scalars(
        select(ChatSession)
        .where(ChatSession.user_id == user.id)
        .order_by(ChatSession.updated_at.desc())
        .limit(20)
    ).all()
    return [_session_out(row) for row in rows]


def delete_session(db: Session, user: User, session_id: str) -> None:
    session = get_session(db, user, session_id)
    db.delete(session)
    db.commit()


def list_session_tool_calls(
    db: Session, user: User, session_id: str
) -> list[ToolCallLogOut]:
    session = get_session(db, user, session_id)
    msg_ids = [m.id for m in session.messages]
    if not msg_ids:
        return []
    rows = db.scalars(
        select(ToolCall)
        .where(ToolCall.message_id.in_(msg_ids))
        .order_by(ToolCall.created_at.asc())
    ).all()
    return [
        ToolCallLogOut(
            id=row.id,
            message_id=row.message_id,
            tool_name=row.tool_name,
            args_json=dict(row.args_json or {}),
            result_json=dict(row.result_json or {}),
            truncated=bool(row.truncated),
            evidence_ids=list(row.evidence_ids or []),
            duration_ms=int(row.duration_ms),
            created_at=row.created_at.isoformat(),
        )
        for row in rows
    ]


def _history(db: Session, session: ChatSession) -> list[ChatMessage]:
    messages = db.scalars(
        select(ChatMessage)
        .where(ChatMessage.session_id == session.id)
        .order_by(ChatMessage.created_at.asc(), ChatMessage.id.asc())
    ).all()
    return list(messages)[-settings.ai_max_history_messages :]


def _previous_user_text(messages: list[ChatMessage], current: str) -> str | None:
    """The user message before the current one (history already includes the current one)."""
    user_texts = [m.content for m in messages if m.role == "user"]
    if user_texts and user_texts[-1] == current:
        user_texts = user_texts[:-1]
    return user_texts[-1] if user_texts else None


def _contents(messages: list[ChatMessage]) -> list[dict[str, Any]]:
    contents: list[dict[str, Any]] = []
    for message in messages:
        role = "user" if message.role == "user" else "model"
        text = message.content[: settings.coach_max_message_chars]
        if contents and contents[-1]["role"] == role:
            contents[-1]["parts"].append({"text": text})
        else:
            contents.append({"role": role, "parts": [{"text": text}]})
    return contents


def _exec_and_log(
    name: str,
    args: dict[str, Any],
    db: Session,
    user: User,
    cache: dict[str, tuple[dict[str, Any], list[Evidence]]],
    tool_logs: list[dict[str, Any]],
) -> tuple[dict[str, Any], list[Evidence]]:
    started = time.perf_counter()
    result, ev_list, _ = execute_tool_with_evidence(name, args, db, user, cache=cache)
    duration_ms = max(0, int((time.perf_counter() - started) * 1000))
    serialized = json.dumps(result, ensure_ascii=False, default=str)
    truncated = len(serialized) > MAX_RESULT_JSON_CHARS
    stored_result = (
        {"truncated": True, "preview": serialized[:4000]} if truncated else result
    )
    tool_logs.append(
        {
            "tool_name": name,
            "args_json": args,
            "result_json": stored_result,
            "truncated": truncated,
            "evidence_ids": [ev.id for ev in ev_list],
            "duration_ms": duration_ms,
        }
    )
    return result, ev_list


def _evidence_catalog_prompt(slot_map: dict[str, Evidence]) -> str:
    catalog = []
    for slot_id, ev in slot_map.items():
        entry: dict[str, Any] = {
            "id": slot_id,
            "label": ev.label,
            "unit": ev.unit,
            "confidence": ev.confidence,
            "formula": ev.formula,
            "asOf": ev.as_of,
        }
        if ev.unit == "text":
            entry["textValue"] = str(ev.value)
        catalog.append(entry)
    return json.dumps(catalog, ensure_ascii=False)


def _generate_two_step(
    db: Session,
    user: User,
    messages: list[ChatMessage],
    user_text: str,
) -> tuple[
    str,
    list[str],
    list[str],
    list[Evidence],
    list[str],
    VerificationSummary,
    list[dict[str, Any]],
]:
    contents = _contents(messages)
    tools_used: list[str] = []
    all_evidence: list[Evidence] = []
    tool_logs: list[dict[str, Any]] = []
    cache: dict[str, tuple[dict[str, Any], list[Evidence]]] = {}

    purchase_info = detect_purchase_intent(
        db, user_text, previous_user_text=_previous_user_text(messages, user_text)
    )
    is_purchase = bool(purchase_info["is_purchase"])
    nudged_purchase = False
    draft_hint = ""

    # ── Step 1: Function-calling loop to collect Evidence ──────────────────────
    for _ in range(MAX_TOOL_ROUNDS + 1):
        payload = gemini_client.generate_content(
            {
                "contents": contents,
                "tools": [{"functionDeclarations": TOOL_DECLARATIONS}],
                "systemInstruction": {"parts": [{"text": TOOL_STEP_SYSTEM_INSTRUCTION}]},
                "generationConfig": {
                    "temperature": 0.2,
                    "maxOutputTokens": settings.ai_max_output_tokens,
                },
            }
        )
        parts = gemini_client.response_parts(payload)
        calls = gemini_client.function_calls_from_parts(parts)
        if calls:
            contents.append({"role": "model", "parts": parts})
            responses = []
            for call in calls:
                tools_used.append(call["name"])
                result, ev_list = _exec_and_log(
                    call["name"], call["args"], db, user, cache, tool_logs
                )
                all_evidence.extend(ev_list)
                responses.append(
                    {
                        "functionResponse": {
                            "name": call["name"],
                            "response": {
                                "result": result,
                                "evidenceCount": len(ev_list),
                            },
                        }
                    }
                )
            contents.append({"role": "user", "parts": responses})
            continue

        # Code-enforced check: purchase questions MUST call simulate_purchase
        if is_purchase and "simulate_purchase" not in tools_used:
            if not nudged_purchase:
                nudged_purchase = True
                contents.append({"role": "model", "parts": parts})
                contents.append(
                    {
                        "role": "user",
                        "parts": [
                            {
                                "text": (
                                    "CHỈ THỊ BẮT BUỘC: Câu hỏi này liên quan đến quyết định mua hàng. "
                                    "Bạn PHẢI gọi công cụ simulate_purchase với tên sản phẩm và giá ước tính "
                                    "trước khi trả lời."
                                )
                            }
                        ],
                    }
                )
                continue
            raise _VerificationBlocked(
                "missing_simulate_purchase",
                "Model không gọi simulate_purchase cho câu hỏi mua sắm.",
            )

        draft_hint = gemini_client.text_from_parts(parts)
        if draft_hint or all_evidence:
            break
        break

    if is_purchase and "simulate_purchase" not in tools_used:
        raise _VerificationBlocked(
            "missing_simulate_purchase",
            "Thiếu simulate_purchase sau vòng tool.",
        )

    if not all_evidence:
        tools_used.append("get_finance_overview")
        _, ov_ev = _exec_and_log("get_finance_overview", {}, db, user, cache, tool_logs)
        all_evidence.extend(ov_ev)

    # ── Step 2: Tool-free JSON writing step using [[Ex]] slots ─────────────────
    slot_map = build_slot_map(all_evidence)
    allowed_texts = [p.name for p in db.scalars(select(Product)).all()]
    allowed_texts.append(user.name)
    if purchase_info.get("product"):
        allowed_texts.append(purchase_info["product"].name)

    writer_contents: list[dict[str, Any]] = [
        {
            "role": "user",
            "parts": [
                {
                    "text": (
                        f"Câu hỏi người dùng: {user_text}\n\n"
                        f"Ngữ cảnh phân tích bước 1: {draft_hint or 'Đã chạy các công cụ tài chính.'}\n\n"
                        f"Danh sách Evidence được phép trích dẫn:\n{_evidence_catalog_prompt(slot_map)}\n\n"
                        'Hãy viết JSON {"answer": "...", "usedEvidence": [...], "caveats": [...]} '
                        "trong đó mọi số liệu dùng placeholder [[E1]], [[E2]]..."
                    )
                }
            ],
        }
    ]

    last_error = "invalid_json"
    for attempt in range(2):
        writer_payload = gemini_client.generate_content(
            {
                "contents": writer_contents,
                "systemInstruction": {"parts": [{"text": WRITER_STEP_SYSTEM_INSTRUCTION}]},
                "generationConfig": _writer_generation_config(),
            }
        )
        writer_parts = gemini_client.response_parts(writer_payload)
        raw_writer_text = gemini_client.text_from_parts(writer_parts)
        vr = verify_and_render(raw_writer_text, slot_map, allowed_texts=allowed_texts)
        if vr.ok:
            return (
                vr.rendered_text,
                fallback.suggest_for_message(user_text),
                tools_used,
                vr.used_evidence,
                vr.caveats,
                vr.verification,
                tool_logs,
            )

        last_error = vr.error_reason or "verifier_blocked"
        if attempt == 0:
            writer_contents.append({"role": "model", "parts": [{"text": raw_writer_text or "{}"}]})
            feedback = (
                "Lỗi: Phản hồi trước không phải JSON hợp lệ có trường answer/usedEvidence/caveats. Hãy trả lại đúng JSON."
                if last_error == "invalid_json"
                else (
                    f"VI PHẠM: Phát hiện số chưa gắn slot ({', '.join(vr.orphan_tokens)}) hoặc slot không tồn tại. "
                    "TUYỆT ĐỐI chỉ dùng slot [[Ex]] từ danh sách Evidence, không viết số trực tiếp."
                )
            )
            writer_contents.append({"role": "user", "parts": [{"text": feedback}]})

    raise _VerificationBlocked(
        "verifier_blocked" if last_error == "orphan_numbers" else last_error,
        f"Verifier từ chối phản hồi sau 2 lần thử ({last_error}).",
    )


def send_message(
    db: Session, user: User, session_id: str, content: str
) -> CoachReplyOut:
    session = get_session(db, user, session_id)
    text = content.strip()
    if not text:
        raise AppError("Tin nhắn không được để trống.", 422, "validation_error")
    if len(text) > settings.coach_max_message_chars:
        raise AppError(
            f"Tin nhắn tối đa {settings.coach_max_message_chars} ký tự.",
            422,
            "validation_error",
        )

    user_message = ChatMessage(
        session_id=session.id,
        role="user",
        content=text,
        suggestions=[],
        evidence=[],
        caveats=[],
    )
    db.add(user_message)
    if session.title == "Cuộc trò chuyện mới":
        session.title = text[:80]
    session.updated_at = utcnow()
    db.commit()

    messages = _history(db, session)
    mode = "gemini"
    suggestions: list[str] = []
    tools_used: list[str] = []
    used_evidence: list[Evidence] = []
    caveats: list[str] = []
    verification = VerificationSummary(status="passed", orphan_numbers=0)
    tool_logs: list[dict[str, Any]] = []

    try:
        if not gemini_client.is_configured():
            raise gemini_client.GeminiError("GEMINI_API_KEY chưa được cấu hình.")
        (
            reply,
            suggestions,
            tools_used,
            used_evidence,
            caveats,
            verification,
            tool_logs,
        ) = _generate_two_step(db, user, messages, text)
    except Exception as exc:  # noqa: BLE001 - any AI failure must degrade to verified fallback
        if isinstance(exc, (_VerificationBlocked, gemini_client.GeminiError)):
            logger.info("Coach fallback: %s", exc)
        else:
            logger.exception("Unexpected error in Gemini coach pipeline; using fallback.")
        mode = "fallback"
        # Only a verifier block marks the message as "blocked"; outages are reported in caveats.
        reason = exc.reason if isinstance(exc, _VerificationBlocked) else None
        if reason:
            fallback_note = _FALLBACK_REASON_CAVEATS.get(
                reason,
                "Câu trả lời AI chưa qua được bước kiểm chứng số liệu; nội dung dưới đây được tính trực tiếp từ dữ liệu của bạn.",
            )
        elif not gemini_client.is_configured():
            fallback_note = "Chưa cấu hình Gemini nên FinPilot dùng chế độ trả lời theo quy tắc, số liệu lấy từ dữ liệu của bạn."
        elif isinstance(exc, gemini_client.GeminiError):
            fallback_note = f"Không gọi được Gemini ({exc}) Câu trả lời dưới đây được tính trực tiếp từ dữ liệu của bạn."
        else:
            fallback_note = "Gemini gặp lỗi khi xử lý; câu trả lời dưới đây được tính trực tiếp từ dữ liệu của bạn."
        (
            reply,
            suggestions,
            used_evidence,
            caveats,
            verification,
            fb_logs,
        ) = fallback.build_reply_with_evidence(
            db,
            user,
            text,
            verification_reason=reason,
            previous_user_text=_previous_user_text(messages, text),
        )
        # Preserve any Step-1 logs + fallback logs, and record fallback tools used
        tool_logs.extend(fb_logs)
        tools_used = [log["tool_name"] for log in tool_logs]
        caveats = [fallback_note, *[c for c in caveats if c != fallback_note]]

    if not reply or not reply.strip():
        # Defence in depth: never persist or render an empty assistant message.
        logger.error("Coach produced an empty reply (mode=%s); using safe message.", mode)
        reply = fallback.NO_EVIDENCE_REPLY

    assistant_message = ChatMessage(
        session_id=session.id,
        role="assistant",
        content=reply,
        suggestions=suggestions,
        evidence=[ev.model_dump(by_alias=True) for ev in used_evidence],
        caveats=caveats,
        verification=verification.model_dump(by_alias=True),
        mode=mode,
    )
    db.add(assistant_message)
    db.flush()
    _persist_tool_logs(db, assistant_message.id, tool_logs)
    session.updated_at = utcnow()
    db.commit()
    db.refresh(assistant_message)

    return CoachReplyOut(
        session_id=session.id,
        message=_message_out(assistant_message),
        mode=mode,  # type: ignore[arg-type]
        tools_used=tools_used,
        evidence=used_evidence,
        caveats=caveats,
        verification=verification,
    )
