#!/usr/bin/env python3
"""Validate the global user-profile schema contract."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
SCHEMA_PATH = ROOT / ".imo/learning/schemas/user-profile.schema.json"


def main() -> int:
    errors: list[str] = []
    schema_path = SCHEMA_PATH
    try:
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"[user profile contracts] failed to read {schema_path}: {exc}", file=sys.stderr)
        return 1
    if not isinstance(schema, dict):
        print(f"[user profile contracts] {schema_path} root must be an object", file=sys.stderr)
        return 1
    if schema.get("type") != "object":
        errors.append(f"{schema_path} must declare type=object")
    if not schema.get("properties"):
        errors.append(f"{schema_path} must declare properties")
    if schema.get("additionalProperties") is not False:
        errors.append(f"{schema_path} must reject additional profile properties")
    required = set(schema.get("required", []))
    expected = {
        "schema_version",
        "profile_id",
        "updated_at",
        "status",
        "summary",
        "preferences",
        "privacy",
        "source_refs",
    }
    if expected - required:
        errors.append(
            f"{schema_path} missing required user profile fields: {', '.join(sorted(expected - required))}"
        )
    properties = schema.get("properties", {})
    status_values = set(properties.get("status", {}).get("enum", []))
    if {"enabled", "disabled"} - status_values:
        errors.append(f"{schema_path} must support enabled and disabled status")
    preferences = properties.get("preferences", {})
    preference_required = set(preferences.get("required", [])) if isinstance(preferences, dict) else set()
    expected_preferences = {"meaning_model", "communication", "workflow", "tool_use", "review_style"}
    if expected_preferences - preference_required:
        errors.append(
            f"{schema_path} missing preference fields: {', '.join(sorted(expected_preferences - preference_required))}"
        )
    privacy = properties.get("privacy", {})
    privacy_properties = privacy.get("properties", {}) if isinstance(privacy, dict) else {}
    if privacy_properties.get("scope", {}).get("const") != "global":
        errors.append(f"{schema_path} privacy.scope must be const global")
    if privacy_properties.get("contains_project_private", {}).get("const") is not False:
        errors.append(f"{schema_path} must reject project-private global profile content")

    if errors:
        print("[user profile contracts] failed", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    print("[user profile contracts] ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
