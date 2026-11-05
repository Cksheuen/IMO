#!/usr/bin/env python3
"""Read a delegated worker's final report from its recent Codex transcript."""

from __future__ import annotations

import argparse
import importlib.util
from pathlib import Path
import sys
import time


def load_extractor():
    path = Path(__file__).resolve().parents[2] / "learn-from-history/scripts/extract_user_messages.py"
    spec = importlib.util.spec_from_file_location("imo_worker_history", path)
    module = importlib.util.module_from_spec(spec)
    # Import the shared reader without writing caches beside it.
    previous = sys.dont_write_bytecode
    try:
        sys.dont_write_bytecode = True
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


def report(spec_file: str, home: Path) -> int:
    extractor = load_extractor()
    roots = extractor.history_roots(home)["codex"]
    cutoff = time.time() - 2 * 24 * 60 * 60
    recent = []
    for path in extractor.history_paths(roots, "codex"):
        try:
            modified = path.stat().st_mtime
        except OSError:
            continue
        if modified >= cutoff:
            recent.append((modified, path))

    warnings = [0]
    for _, path in sorted(recent, key=lambda item: item[0], reverse=True):
        matched = False
        awaiting_completion = False
        completion = None
        for _, row in extractor.records(path, warnings):
            payload = row.get("payload")
            if not isinstance(payload, dict):
                continue
            user_message = extractor.user_text(row, "codex")
            if spec_file in user_message:
                matched = True
                awaiting_completion = True
                completion = None
            elif user_message:
                awaiting_completion = False
            elif awaiting_completion and row.get("type") == "event_msg" and payload.get("type") == "task_complete":
                completion = payload
                awaiting_completion = False
        if matched:
            if completion is None:
                print(f"still running: {spec_file}", file=sys.stderr)
                return 1
            message = completion.get("last_agent_message")
            if isinstance(message, str):
                print(message)
                return 0
            break
    print(f"no finished report for {spec_file}", file=sys.stderr)
    return 1


def self_test() -> int:
    from contextlib import redirect_stderr, redirect_stdout
    from io import StringIO
    import json
    import os
    import tempfile

    with tempfile.TemporaryDirectory() as raw:
        home = Path(raw)
        sessions = home / ".codex/sessions"
        spec_file = str(home / "task.md")
        next_spec = str(home / "task-b.md")
        now = time.time()

        def user(spec_path: str) -> dict:
            return {"type": "response_item", "payload": {"role": "user", "content": [
                {"type": "input_text", "text": f"[delegated] Read {spec_path} and carry it out exactly."},
            ]}}

        def complete(message: str) -> dict:
            return {"type": "event_msg", "payload": {
                "type": "task_complete", "last_agent_message": message,
            }}

        def session(path: Path, rows: list[dict], modified: float) -> None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
            os.utime(path, (modified, modified))

        def run(spec_path: str) -> tuple:
            output, errors = StringIO(), StringIO()
            with redirect_stdout(output), redirect_stderr(errors):
                code = main([spec_path, "--home", str(home)])
            return code, output.getvalue(), errors.getvalue()

        session(sessions / "worker.jsonl", [
            user(spec_file), complete("report A\nsecond line"),
            user(next_spec), complete("report B"), complete("later completion"),
        ], now - 30)
        session(sessions / "unrelated.jsonl", [
            user("unrelated.md"),
            {"type": "response_item", "payload": {"role": "assistant", "content": [
                {"type": "output_text", "text": f"Mentioned {spec_file} in an assistant message."},
            ]}},
            complete("unrelated report"),
        ], now)
        assert run(spec_file) == (0, "report A\nsecond line\n", "")
        assert run(next_spec) == (0, "report B\n", "")
        assert run("missing.md") == (1, "", "no finished report for missing.md\n")

        session(home / ".codex/archived_sessions/old.jsonl", [
            user("old.md"), complete("old report"),
        ], now - 3 * 24 * 60 * 60)
        assert run("old.md") == (1, "", "no finished report for old.md\n")

        session(sessions / "running.jsonl", [
            user(spec_file), user(next_spec), complete("superseding report B"),
        ], now - 10)
        assert run(spec_file) == (1, "", f"still running: {spec_file}\n")
        assert run(next_spec) == (0, "superseding report B\n", "")

        session(sessions / "running.jsonl", [
            user(spec_file), complete("stale report"),
            {"type": "event_msg", "payload": {
                "type": "user_message", "message": f"[delegated] Read {spec_file} again.",
            }},
        ], now - 10)
        assert run(spec_file) == (1, "", f"still running: {spec_file}\n")

        session(sessions / "running.jsonl", [
            user(spec_file), complete("stale report"),
            user(spec_file), complete("revised report A"),
            user(next_spec), complete("report B"),
        ], now - 10)
        assert run(spec_file) == (0, "revised report A\n", "")
    print("worker_report self-test: ok")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec_file", nargs="?")
    parser.add_argument("--home", type=Path, default=Path.home())
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    if not args.spec_file:
        parser.error("spec-file is required")
    return report(args.spec_file, args.home.expanduser())


if __name__ == "__main__":
    raise SystemExit(main())
