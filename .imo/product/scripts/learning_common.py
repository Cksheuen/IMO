from __future__ import annotations

from datetime import datetime, timezone
import json
import sys
from typing import Any

import root_resolver

GLOBAL_ROOT = root_resolver.resolve_global_root()
USER_PROFILE_PATH = root_resolver.global_runtime_root(GLOBAL_ROOT) / "learning/user-profile.json"
USER_PROFILE_DISPLAY_PATH = "~/.imo/runtime/learning/user-profile.json"
USER_PROFILE_STATUSES = {"enabled", "disabled"}
USER_PROFILE_PREFERENCE_KEYS = ("meaning_model", "communication", "workflow", "review_style", "tool_use")
MAX_PROFILE_CONTEXT_CHARS = 1400
MAX_PROFILE_CONTEXT_LINES = 8


def _compact_text(value: str, limit: int) -> str:
    compact = " ".join(value.strip().split())
    if len(compact) <= limit:
        return compact
    return compact[: limit - 3].rstrip() + "..."


def _string_list(value: Any) -> list[str] | None:
    if not isinstance(value, list):
        return None
    result: list[str] = []
    for item in value:
        if not isinstance(item, str) or not item.strip():
            return None
        result.append(" ".join(item.strip().split()))
    return result


def _dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        compact = " ".join(value.strip().split())
        if not compact or compact in seen:
            continue
        seen.add(compact)
        result.append(compact)
    return result


def _value(item: dict[str, Any], key: str, default: str = "-") -> str:
    value = item.get(key)
    if value is None or value == "":
        return default
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=True, sort_keys=True)


def _require_value(args: list[str], index: int, option: str) -> tuple[str | None, int]:
    if index + 1 >= len(args) or args[index + 1].startswith("--"):
        print(f"[imo learning] missing value for {option}", file=sys.stderr)
        return None, index + 1
    return args[index + 1], index + 2


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
