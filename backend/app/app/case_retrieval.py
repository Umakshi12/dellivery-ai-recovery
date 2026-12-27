"""Retrieve similar labelled NDR conversations for few-shot intent classification.

Set NDR_CASES_PATH to a ZIP containing sample_conversations.jsonl or to a JSONL file.
The dataset is optional; absence never blocks customer chat.
"""
from __future__ import annotations

import json
import os
import re
import zipfile
from functools import lru_cache
from pathlib import Path

from .pii import mask_pii

TOKEN_RE = re.compile(r"[\\w\\u0900-\\u097f\\u0b80-\\u0bff]+", re.UNICODE)


def _tokens(value: str) -> set[str]:
    return {token.lower() for token in TOKEN_RE.findall(value or "") if len(token) > 1}


@lru_cache(maxsize=4)
def _load_cases(path: str, mtime_ns: int) -> tuple[dict, ...]:
    source = Path(path)
    if not source.is_file():
        return ()
    try:
        if source.suffix.lower() == ".zip":
            with zipfile.ZipFile(source) as archive:
                names = [name for name in archive.namelist() if name.endswith("sample_conversations.jsonl")]
                if not names:
                    return ()
                raw = archive.read(names[0]).decode("utf-8-sig")
        else:
            raw = source.read_text(encoding="utf-8-sig")
        rows = []
        for line in raw.splitlines():
            if not line.strip():
                continue
            item = json.loads(line)
            if isinstance(item, dict) and item.get("customer_turns") and item.get("gold", {}).get("action"):
                rows.append(item)
        return tuple(rows)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile, UnicodeDecodeError):
        return ()


def retrieve_case_examples(
    text: str,
    *,
    language: str = "unknown",
    reason_code: str = "unknown",
    exclude_case_id: str | None = None,
    limit: int = 3,
) -> list[dict[str, str]]:
    """Return top labelled examples by lexical similarity + metadata agreement."""
    configured = os.getenv("NDR_CASES_PATH", "backend/app/evals/sample_conversations.zip")
    source = Path(configured)
    try:
        cases = _load_cases(str(source.resolve()), source.stat().st_mtime_ns)
    except OSError:
        return []

    query_tokens = _tokens(text)
    ranked: list[tuple[float, dict[str, str]]] = []
    for case in cases:
        case_id = str(case.get("conversation_id", ""))
        if exclude_case_id and case_id == exclude_case_id:
            continue
        turns = case.get("customer_turns", [])
        transcript = " ".join(str(turn) for turn in turns[-6:])
        case_tokens = _tokens(transcript)
        overlap = len(query_tokens & case_tokens) / max(1, len(query_tokens | case_tokens))
        score = overlap
        if language and language != "unknown" and case.get("language") == language:
            score += 0.15
        if reason_code and reason_code != "unknown" and str(case.get("reason_code", "")).lower() == reason_code.lower():
            score += 0.25
        if score <= 0:
            continue
        action = str(case.get("gold", {}).get("action", "unknown"))
        ranked.append((score, {
            "language": str(case.get("language", "unknown")),
            "reason_code": str(case.get("reason_code", "unknown")),
            "customer_example": mask_pii(transcript[-700:]),
            "labelled_intent": action,
            "similarity": f"{score:.3f}",
        }))
    ranked.sort(key=lambda pair: pair[0], reverse=True)
    return [example for _, example in ranked[:max(0, min(limit, 5))]]
