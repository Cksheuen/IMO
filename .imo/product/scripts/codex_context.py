#!/usr/bin/env python3
"""Emit repo-aware IMO context for global Codex hook injection."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import sys
import tempfile

try:
    import project_profile
except Exception:  # pragma: no cover - hook must degrade cleanly
    project_profile = None

try:
    import learning_profile
except Exception:  # pragma: no cover - profile context must degrade cleanly
    learning_profile = None

import root_resolver

SOURCE_ROOT = Path(__file__).resolve().parents[3]
RULES_PATH = SOURCE_ROOT / ".imo/product/rules/rules.json"
STANDARD_LINES_REL = Path("runtime/context/standard.lines")
_CATEGORY_HEADING_RE = re.compile(r"^-\s+[a-z0-9_]+:$", re.IGNORECASE)
_OMISSION_LINE_RE = re.compile(r"^-\s*\(\d+\s+profile items omitted\b")
CONTEXT_MODE_BUDGETS = {
    "compact": 1400,
    "standard": 5900,
    "worker": 1400,
}
WORKER_EXCLUDED_RULES = {"delegated-coding"}
# The originator the delegate skill's codex_app.py gives Codex App worker threads.
WORKER_ORIGINATOR = "imo-delegate"
SECTION_BUDGETS = {
    "compact": {
        "rules": (2, 420),
        "project_profile": (3, 360),
        "user_profile": (4, 500),
    },
    "standard": {
        "rules": (5, 1000),
        "project_profile": (3, 220),
        "user_profile": (40, 4000),
    },
}
DEFAULT_CONTEXT_MODE = "standard"
PRIORITY_LINE = (
    "Priority: current user instruction > repo/task rules > current local evidence > "
    "project profile > user profile."
)


def _arg_value(args: list[str], option: str) -> str | None:
    if option not in args:
        return None
    index = args.index(option)
    if index + 1 >= len(args):
        return None
    return args[index + 1]


def _valid_modes() -> str:
    return "|".join(CONTEXT_MODE_BUDGETS)


def _validate_args(args: list[str]) -> str | None:
    index = 0
    while index < len(args):
        arg = args[index]
        if arg in {"--empty", "--stats"}:
            index += 1
            continue
        if arg == "--event":
            if index + 1 >= len(args) or args[index + 1] not in {"SessionStart", "UserPromptSubmit"}:
                return "--event must be SessionStart or UserPromptSubmit"
            index += 2
            continue
        if arg == "--mode":
            if index + 1 >= len(args) or args[index + 1].startswith("--"):
                return "--mode requires a value"
            if args[index + 1] not in CONTEXT_MODE_BUDGETS:
                return f"--mode must be one of: {_valid_modes()}"
            index += 2
            continue
        return f"unsupported argument: {arg}"

    if "--mode" not in args:
        env_mode = os.environ.get("IMO_CONTEXT_MODE")
        if env_mode and env_mode not in CONTEXT_MODE_BUDGETS:
            return f"IMO_CONTEXT_MODE must be one of: {_valid_modes()}"
    return None


def _session_originator(data: dict) -> str | None:
    path = data.get("transcript_path")
    if not isinstance(path, str) or not path:
        return None
    try:
        with open(path, encoding="utf-8") as transcript:
            meta = json.loads(transcript.readline())
    except (OSError, ValueError):
        return None
    payload = meta.get("payload") if isinstance(meta, dict) else None
    return payload.get("originator") if isinstance(payload, dict) else None


def _context_mode(args: list[str], data: dict) -> str:
    mode = _arg_value(args, "--mode") or os.environ.get("IMO_CONTEXT_MODE")
    if mode:
        return mode
    # Codex App workers share the daemon's environment, so their thread originator marks them instead.
    return "worker" if _session_originator(data) == WORKER_ORIGINATOR else DEFAULT_CONTEXT_MODE


def _read_hook_input() -> dict:
    if "--empty" in sys.argv[1:]:
        return {}
    try:
        data = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _compact_text(value: str, limit: int) -> str:
    compact = " ".join(value.strip().split())
    if len(compact) <= limit:
        return compact
    return compact[: limit - 3].rstrip() + "..."


def _bounded_lines(lines: list[str], *, max_lines: int, max_chars: int) -> list[str]:
    bounded: list[str] = []
    total = 0
    for line in lines:
        compact = " ".join(line.strip().split())
        if not compact:
            continue
        if len(compact) > max_chars:
            compact = _compact_text(compact, max_chars)
        next_total = total + len(compact)
        if bounded and next_total > max_chars:
            break
        bounded.append(compact)
        total = next_total
        if len(bounded) >= max_lines:
            break
    return bounded


def _active_rule_context(
    max_lines: int, max_chars: int, excluded_rules: set[str] | None = None,
) -> list[str]:
    try:
        metadata = json.loads(RULES_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []

    rules = metadata.get("rules")
    if not isinstance(rules, list):
        return []

    lines: list[str] = []
    excluded_positions: set[int] = set()
    for rule in rules:
        if not isinstance(rule, dict):
            continue
        modes = rule.get("integration_modes")
        if (
            rule.get("status") == "active"
            and rule.get("default_enabled") is True
            and isinstance(modes, list)
            and "context-guidance" in modes
        ):
            name = rule.get("name")
            summary = rule.get("context_summary")
            if isinstance(name, str) and isinstance(summary, str) and name.strip() and summary.strip():
                if excluded_rules and rule.get("id") in excluded_rules:
                    excluded_positions.add(len(lines))
                lines.append(f"- {name.strip()}: {summary.strip()}")
    # Apply exclusions after budgeting so workers cannot pull in later rules.
    bounded = _bounded_lines(lines, max_lines=max_lines, max_chars=max_chars)
    return [line for index, line in enumerate(bounded) if index not in excluded_positions]


def _project_profile_context(
    project_root: Path | None,
    *,
    max_lines: int,
    max_chars: int,
) -> list[str]:
    if project_root is None:
        return []
    if project_profile is None:
        return []
    try:
        return project_profile.context_lines(max_lines=max_lines, max_chars=max_chars)
    except Exception:
        return ["- status: invalid (project profile context could not be read)."]


def _user_profile_context(
    max_lines: int,
    max_chars: int,
    *,
    global_root: Path | None = None,
) -> list[str]:
    if learning_profile is None:
        return []
    try:
        if global_root is not None:
            profile_path = root_resolver.global_runtime_root(global_root) / "learning/user-profile.json"
            return learning_profile.user_profile_context_lines(
                max_lines=max_lines,
                max_chars=max_chars,
                profile_path=profile_path,
            )
        return learning_profile.user_profile_context_lines(max_lines=max_lines, max_chars=max_chars)
    except Exception:
        return []


def standard_lines_path(global_root: Path | None = None) -> Path:
    root = global_root or root_resolver.resolve_global_root()
    return root / STANDARD_LINES_REL


def _normalize_standard_line(raw: str) -> str | None:
    stripped = raw.strip()
    if not stripped:
        return None
    if stripped in {"<imo-context>", "</imo-context>", "Active IMO rules:", "Project profile:", "User profile:"}:
        return None
    if stripped.startswith(("Mode:", "Boundary:", "Priority:", "#")):
        return None
    if _CATEGORY_HEADING_RE.match(stripped) or _OMISSION_LINE_RE.match(stripped):
        return None
    if stripped.startswith("- summary:"):
        stripped = stripped[len("- summary:"):].strip()
    elif stripped.startswith("- "):
        stripped = stripped[2:].strip()
    compact = " ".join(stripped.split())
    return compact or None


def standard_context_lines(global_root: Path | None = None) -> list[str]:
    budgets = SECTION_BUDGETS["standard"]
    rule_lines, rule_chars = budgets["rules"]
    user_lines, user_chars = budgets["user_profile"]
    raw_lines = (
        _active_rule_context(rule_lines, rule_chars)
        + _user_profile_context(user_lines, user_chars, global_root=global_root)
    )
    seen: set[str] = set()
    result: list[str] = []
    for raw in raw_lines:
        cleaned = _normalize_standard_line(raw)
        if not cleaned or cleaned in seen:
            continue
        seen.add(cleaned)
        result.append(cleaned)
    return result


def write_standard_lines(global_root: Path | None = None) -> tuple[Path, list[str]]:
    path = standard_lines_path(global_root)
    lines = standard_context_lines(global_root=global_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    content = ("\n".join(lines) + "\n") if lines else ""
    fd, temporary = tempfile.mkstemp(prefix=".standard-lines-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(content)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return path, lines


def _build_sections(data: dict, mode: str) -> list[tuple[str, list[str]]]:
    cwd = data.get("cwd")
    project_root = root_resolver.resolve_project_root(cwd) if isinstance(cwd, str) and cwd else root_resolver.resolve_project_root()
    budgets = SECTION_BUDGETS["standard" if mode == "worker" else mode]
    base_lines = [
        "<imo-context>",
        f"Mode: IMO context ({mode})",
        "Boundary: IMO context is advisory; repository and platform-native workflows remain authoritative.",
        PRIORITY_LINE,
    ]
    if mode == "worker":
        base_lines.insert(2,
            "Delegated worker: follow the spec you were given; do not start workers "
            "or ask the user; end with the report."
        )
    sections: list[tuple[str, list[str]]] = [("base", base_lines)]

    rule_lines, rule_chars = budgets["rules"]
    rule_context = _active_rule_context(
        rule_lines, rule_chars, WORKER_EXCLUDED_RULES if mode == "worker" else None,
    )
    if rule_context:
        sections.append(("rules", ["Active IMO rules:"] + rule_context))

    if mode == "worker":
        sections.append(("note", ["</imo-context>"]))
        return sections

    profile_lines, profile_chars = budgets["project_profile"]
    profile_context = _project_profile_context(
        project_root,
        max_lines=profile_lines,
        max_chars=profile_chars,
    )
    if profile_context:
        sections.append(("project_profile", ["Project profile:"] + profile_context))

    user_lines, user_chars = budgets["user_profile"]
    user_profile_context = _user_profile_context(user_lines, user_chars)
    if user_profile_context:
        sections.append(("user_profile", ["User profile:"] + user_profile_context))

    sections.append(("note", ["</imo-context>"]))
    return sections


def _render_sections(sections: list[tuple[str, list[str]]], mode: str) -> tuple[str, dict[str, dict[str, int]]]:
    max_chars = CONTEXT_MODE_BUDGETS[mode]
    closing = "</imo-context>"
    closing_len = len(closing) + 1
    minimum_counts = {
        "rules": 2,
        "project_profile": 2,
        "user_profile": 2,
    }

    kept_by_section: dict[str, list[str]] = {}
    used = 0

    for label, lines in sections:
        if label == "note":
            continue
        content = [line for line in lines if line != closing]
        if not content:
            continue
        if label == "base":
            reserved: list[str] = []
            for line in content:
                line_len = len(line) + 1
                if used + line_len + closing_len > max_chars:
                    break
                reserved.append(line)
                used += line_len
            if reserved:
                kept_by_section[label] = reserved
            continue
        # Profile rendering already admits whole items and reserves its omission notice.
        minimum = len(content) if label == "user_profile" else minimum_counts.get(label, 0)
        if not minimum or len(content) < minimum:
            continue
        reserved_cost = sum(len(line) + 1 for line in content[:minimum])
        if used + reserved_cost + closing_len > max_chars:
            continue
        kept_by_section[label] = content[:minimum]
        used += reserved_cost

    for label, lines in sections:
        if label in ("base", "note"):
            continue
        kept = kept_by_section.get(label)
        if not kept:
            continue
        for line in lines[len(kept):]:
            if line == closing:
                continue
            line_len = len(line) + 1
            if used + line_len + closing_len > max_chars:
                break
            kept.append(line)
            used += line_len

    rendered: list[str] = []
    section_stats: dict[str, dict[str, int]] = {}
    for label, _ in sections:
        kept = kept_by_section.get(label)
        if not kept:
            continue
        rendered.extend(kept)
        section_stats[label] = {
            "chars": len("\n".join(kept)),
            "lines": len(kept),
        }
    rendered.append(closing)
    context = "\n".join(rendered)
    return context, section_stats


def _build_context_with_stats(data: dict, mode: str) -> tuple[str, dict[str, object]]:
    sections = _build_sections(data, mode)
    context, section_stats = _render_sections(sections, mode)
    total_chars = len(context)
    stats: dict[str, object] = {
        "mode": mode,
        "budget_chars": CONTEXT_MODE_BUDGETS[mode],
        "total_chars": total_chars,
        "total_lines": context.count("\n") + 1,
        "approx_tokens": {
            "chars_per_3": (total_chars + 2) // 3,
            "chars_per_4": (total_chars + 3) // 4,
        },
        "sections": section_stats,
    }
    return context, stats


def _build_context(data: dict, mode: str = DEFAULT_CONTEXT_MODE) -> str:
    context, _ = _build_context_with_stats(data, mode)
    return context


def main() -> int:
    if os.environ.get("IMO_HOOKS") == "0" or os.environ.get("IMO_DISABLE_HOOKS") == "1":
        return 0

    args = sys.argv[1:]
    validation_error = _validate_args(args)
    if validation_error is not None:
        print(f"imo codex context: {validation_error}", file=sys.stderr)
        return 64

    data = _read_hook_input()
    mode = _context_mode(args, data)
    context, stats = _build_context_with_stats(data, mode)
    if "--stats" in args:
        print(json.dumps(stats, sort_keys=True))
        return 0

    output = {
        "hookSpecificOutput": {
            "hookEventName": _arg_value(args, "--event") or "UserPromptSubmit",
            "additionalContext": context,
        }
    }
    print(json.dumps(output))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
