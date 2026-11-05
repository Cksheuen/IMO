#!/usr/bin/env python3
"""User profile command dispatcher."""
from __future__ import annotations

import sys

from learning_profile import (
    _profile_status,
    _profile_inspect,
    _profile_update,
    _profile_toggle,
    _profile_export,
    _profile_import,
    user_profile_context_lines,
)

__all__ = ["main", "user_profile_context_lines"]


def _usage() -> str:
    return """Usage:
  scripts/imo.sh learning profile status [--json]
  scripts/imo.sh learning profile inspect [--json]
  scripts/imo.sh learning profile update --summary <text> [options]
  scripts/imo.sh learning profile enable
  scripts/imo.sh learning profile disable
  scripts/imo.sh learning profile export [--output <path>]
  scripts/imo.sh learning profile import --input <path>

Profile update options:
  --display-name <text>     Optional user-facing name
  --meaning <text>          How to interpret the user's phrasing or intent. Repeatable
  --communication <text>    Communication preference. Repeatable
  --workflow <text>         Workflow preference. Repeatable
  --tool-use <text>         Tool-use preference. Repeatable
  --review-style <text>     Review / feedback preference. Repeatable
  --source-ref <ref>        Evidence or review pointer. Repeatable
  --replace                 Replace provided preference lists instead of appending
"""


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in {"-h", "--help", "help"}:
        print(_usage(), end="")
        return 0

    command = args[0]
    if command == "profile" and len(args) >= 2:
        profile_command = args[1]
        if profile_command == "status":
            return _profile_status(args[2:])
        if profile_command == "inspect":
            return _profile_inspect(args[2:])
        if profile_command == "update":
            return _profile_update(args[2:])
        if profile_command == "enable" and len(args) == 2:
            return _profile_toggle("enabled")
        if profile_command == "disable" and len(args) == 2:
            return _profile_toggle("disabled")
        if profile_command == "export":
            return _profile_export(args[2:])
        if profile_command == "import":
            return _profile_import(args[2:])

    print(_usage(), end="", file=sys.stderr)
    print(f"\nUnsupported learning command: {' '.join(args)}", file=sys.stderr)
    return 64


if __name__ == "__main__":
    sys.exit(main())
