"""Draft JSON parser, slot validator, orphan-number blocker, and VN renderer."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from app.schemas.evidence import Evidence, VerificationSummary
from app.services.ai.evidence import format_evidence_value

_SLOT_RE = re.compile(r"\[\[([A-Za-z0-9_\-]+)\]\]")
_CODE_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", flags=re.IGNORECASE)
_NUMBER_RE = re.compile(r"(?<![A-Za-zÀ-ỹ0-9_])[-+]?\d+(?:[.,]\d+)*(?:%)?")
_LINE_ORDINAL_RE = re.compile(r"(?m)^\s*\d{1,2}[.)]\s+")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?\n])\s+")

# Fixed rule/methodology labels that are not fabricated user figures
_ALLOWLIST_PATTERNS = (
    re.compile(r"\b50\s*[/–\-]\s*30\s*[/–\-]\s*20\b"),
    re.compile(r"\b(?:10|20|30|50)%\s*(?:nhu cầu|mong muốn|tương lai)", flags=re.IGNORECASE),
    re.compile(r"\b(?:iPhone\s*\d+(?:\s*Pro(?:\s*Max)?)?|Series\s*\d+|WH-1000XM\d|XM\d|M[1-4]|A\d{2}\s*Pro|256GB|512GB|128GB|1TB|46mm|48MP)\b", flags=re.IGNORECASE),
    re.compile(r"\b(?:P10|P50|P90)\b", flags=re.IGNORECASE),
)


@dataclass
class VerificationResult:
    ok: bool
    rendered_text: str
    used_evidence: list[Evidence] = field(default_factory=list)
    caveats: list[str] = field(default_factory=list)
    verification: VerificationSummary = field(
        default_factory=lambda: VerificationSummary(status="passed", orphan_numbers=0)
    )
    error_reason: str | None = None
    orphan_tokens: list[str] = field(default_factory=list)


def build_slot_map(evidence_list: list[Evidence]) -> dict[str, Evidence]:
    """Assign deterministic aliases E1, E2, ... while deduplicating by Evidence.id."""
    seen_ids: set[str] = set()
    slot_map: dict[str, Evidence] = {}
    idx = 1
    for ev in evidence_list:
        if ev.id in seen_ids:
            continue
        seen_ids.add(ev.id)
        slot_map[f"E{idx}"] = ev
        idx += 1
    return slot_map


def parse_writer_json(raw_text: str) -> dict[str, Any] | None:
    """Parse Gemini Step-2 JSON output, tolerating accidental markdown fences."""
    cleaned = _CODE_FENCE_RE.sub("", raw_text or "").strip()
    if not cleaned:
        return None
    try:
        parsed = json.loads(cleaned)
    except ValueError:
        # Try extracting first JSON object if surrounding prose exists
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start == -1 or end <= start:
            return None
        try:
            parsed = json.loads(cleaned[start : end + 1])
        except ValueError:
            return None

    if not isinstance(parsed, dict):
        return None
    answer = parsed.get("answer")
    if not isinstance(answer, str) or not answer.strip():
        return None
    used = parsed.get("usedEvidence")
    if used is None:
        used = parsed.get("used_evidence")
    caveats = parsed.get("caveats")
    return {
        "answer": answer.strip(),
        "used_evidence": [str(x).strip() for x in used] if isinstance(used, list) else [],
        "caveats": [str(x).strip() for x in caveats if str(x).strip()] if isinstance(caveats, list) else [],
    }


def find_orphan_numbers(
    draft_answer: str,
    *,
    allowed_texts: list[str] | None = None,
) -> list[str]:
    """Detect any numeric literal in draft_answer outside [[Ex]] slots and allowlist."""
    # Remove valid-syntax slots first so slot IDs like [[E1]] are not scanned as numbers
    scrubbed = _SLOT_RE.sub(" __SLOT__ ", draft_answer)
    # Remove line-leading list ordinals ("1. ", "2) ")
    scrubbed = _LINE_ORDINAL_RE.sub(" ", scrubbed)
    # Strip caller-approved texts (e.g. full product names) first, longest first, so the
    # generic allowlist patterns cannot split a name such as 'MacBook Air 13" M3 256GB'.
    for token in sorted(allowed_texts or [], key=len, reverse=True):
        if token and len(token) >= 2:
            scrubbed = scrubbed.replace(token, " ")
    for pattern in _ALLOWLIST_PATTERNS:
        scrubbed = pattern.sub(" ", scrubbed)

    matches = _NUMBER_RE.findall(scrubbed)
    return [m for m in matches if m]


def _strip_unknown_slot_sentences(
    answer: str, slot_map: dict[str, Evidence]
) -> tuple[str, list[str]]:
    """Remove sentences containing unknown [[Ex]] slot IDs."""
    unknown_ids: list[str] = []
    lines = answer.splitlines()
    kept_lines: list[str] = []

    for line in lines:
        if not line.strip():
            kept_lines.append(line)
            continue
        sentences = _SENTENCE_SPLIT_RE.split(line)
        kept_sentences: list[str] = []
        for sentence in sentences:
            slots = _SLOT_RE.findall(sentence)
            bad = [s for s in slots if s not in slot_map]
            if bad:
                unknown_ids.extend(bad)
            else:
                kept_sentences.append(sentence)
        if kept_sentences:
            kept_lines.append(" ".join(kept_sentences))

    return "\n".join(kept_lines).strip(), unknown_ids


def render_slots(text: str, slot_map: dict[str, Evidence]) -> tuple[str, list[Evidence]]:
    """Replace [[Ex]] slots with VN-formatted values and return ordered used Evidence."""
    used: list[Evidence] = []
    seen: set[str] = set()

    def _replace(match: re.Match[str]) -> str:
        key = match.group(1)
        ev = slot_map.get(key)
        if not ev:
            return match.group(0)
        if ev.id not in seen:
            seen.add(ev.id)
            used.append(ev)
        return format_evidence_value(ev)

    rendered = _SLOT_RE.sub(_replace, text)
    return rendered, used


def verify_and_render(
    raw_text: str,
    slot_map: dict[str, Evidence],
    *,
    allowed_texts: list[str] | None = None,
    already_parsed: dict[str, Any] | None = None,
) -> VerificationResult:
    """Validate Step-2 JSON, block orphan numbers, strip unknown slots, and render VN output."""
    parsed = already_parsed or parse_writer_json(raw_text)
    if not parsed:
        return VerificationResult(
            ok=False,
            rendered_text="",
            verification=VerificationSummary(
                status="blocked", orphan_numbers=0, reason="invalid_json"
            ),
            error_reason="invalid_json",
        )

    draft = parsed["answer"]
    cleaned_draft, unknown_slots = _strip_unknown_slot_sentences(draft, slot_map)
    if not cleaned_draft:
        return VerificationResult(
            ok=False,
            rendered_text="",
            verification=VerificationSummary(
                status="blocked", orphan_numbers=0, reason="unknown_evidence_slots"
            ),
            error_reason="unknown_evidence_slots",
        )

    orphans = find_orphan_numbers(cleaned_draft, allowed_texts=allowed_texts)
    if orphans:
        return VerificationResult(
            ok=False,
            rendered_text="",
            verification=VerificationSummary(
                status="blocked",
                orphan_numbers=len(orphans),
                reason="orphan_numbers",
            ),
            error_reason="orphan_numbers",
            orphan_tokens=orphans,
        )

    rendered, used_evidence = render_slots(cleaned_draft, slot_map)
    # Also attach any Evidence explicitly declared in usedEvidence if valid & missing
    used_ids = {ev.id for ev in used_evidence}
    for slot_id in parsed["used_evidence"]:
        ev = slot_map.get(slot_id)
        if ev and ev.id not in used_ids:
            used_ids.add(ev.id)
            used_evidence.append(ev)

    status = "repaired" if unknown_slots else "passed"
    return VerificationResult(
        ok=True,
        rendered_text=rendered,
        used_evidence=used_evidence,
        caveats=parsed["caveats"],
        verification=VerificationSummary(status=status, orphan_numbers=0),
    )
