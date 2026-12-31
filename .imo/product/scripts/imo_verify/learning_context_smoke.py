from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import codex_context

from .runner import ROOT


def _run_learning_context_smoke() -> bool:
    print("[imo verify] profile and rule context injection")
    try:
        context = subprocess.run(
            ["./imo", "codex", "context", "--empty"],
            cwd=ROOT,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        if context.returncode != 0:
            print("[imo verify] failed: codex context", file=sys.stderr)
            return False
        additional_context = json.loads(context.stdout)["hookSpecificOutput"]["additionalContext"]
        context_lines = additional_context.splitlines()
        rules_start = context_lines.index("Active IMO rules:")
        rule_names: list[str] = []
        rule_summaries: list[str] = []
        for line in context_lines[rules_start + 1:]:
            if not line.startswith("- "):
                break
            rule_names.append(line[2:].split(":", 1)[0])
            rule_summaries.append(line)
        expected_rule_names = [
            "Delegated Coding",
            "Chameleon",
            "Structured Development",
            "Focused Context Reading",
            "Evidence First",
            "Invariant-First Testing",
        ]
        if rule_names != expected_rule_names:
            print("[imo verify] failed: active rule order/count mismatch", file=sys.stderr)
            return False

        stats = subprocess.run(
            ["./imo", "codex", "context", "--empty", "--stats"],
            cwd=ROOT,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        if stats.returncode != 0:
            print("[imo verify] failed: codex context stats", file=sys.stderr)
            return False
        stats_payload = json.loads(stats.stdout)
        if stats_payload.get("mode") != "standard" or stats_payload.get("budget_chars") != 5900:
            print("[imo verify] failed: standard context stats mode/budget", file=sys.stderr)
            return False
        if stats_payload.get("total_chars", 5901) > stats_payload.get("budget_chars", 0):
            print("[imo verify] failed: standard context exceeded budget", file=sys.stderr)
            return False
        base_sections = codex_context._build_sections({}, "standard")
        base_lines = next(lines for label, lines in base_sections if label == "base")
        rules_lines = ["Active IMO rules:"] + [
            f"- Rule {index}: " + "r" * 190 for index in range(1, 6)
        ]
        profile_marker = "- profile-marker-" + "p" * (220 - len("- profile-marker-"))
        user_marker = "- user-marker-" + "u" * (4000 - len("- user-marker-"))
        synthetic_sections = [
            ("base", base_lines),
            ("rules", rules_lines),
            ("project_profile", ["Project profile:", profile_marker]),
            ("user_profile", ["User profile:", user_marker]),
            ("note", ["</imo-context>"]),
        ]
        rendered, _ = codex_context._render_sections(synthetic_sections, "standard")
        for required in (
            "Project profile:",
            profile_marker,
            "User profile:",
            user_marker,
        ):
            if required not in rendered:
                print("[imo verify] failed: synthetic section content missing", file=sys.stderr)
                return False
        if len(rendered) > 5900:
            print("[imo verify] failed: synthetic context exceeded budget", file=sys.stderr)
            return False

        # Main-session modes retain delegation guidance and its route.
        for mode in ("compact", "standard"):
            mode_context, _ = codex_context._render_sections(
                codex_context._build_sections({}, mode), mode
            )
            if any(line.startswith(("Entrypoint:", "Cwd:", "Project root:")) for line in mode_context.splitlines()):
                print(f"[imo verify] failed: {mode} context includes removed header lines", file=sys.stderr)
                return False
            for marker in (
                "Main is a thin coordinator/manager",
                "auto-fan-out via orchestrate",
                "user-named executor/model",
            ):
                if marker not in mode_context:
                    print(f"[imo verify] failed: {mode} delegation missing {marker}", file=sys.stderr)
                    return False

        compact_env = os.environ.copy()
        compact_env["IMO_CONTEXT_MODE"] = "compact"
        compact_stats = subprocess.run(
            ["./imo", "codex", "context", "--empty", "--stats"],
            cwd=ROOT,
            env=compact_env,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        if compact_stats.returncode != 0:
            print("[imo verify] failed: compact codex context stats", file=sys.stderr)
            return False
        compact_payload = json.loads(compact_stats.stdout)
        if compact_payload.get("mode") != "compact" or compact_payload.get("budget_chars") != 1400:
            print("[imo verify] failed: compact context stats mode/budget", file=sys.stderr)
            return False
        if compact_payload.get("total_chars", 1401) > compact_payload.get("budget_chars", 0):
            print("[imo verify] failed: compact context exceeded budget", file=sys.stderr)
            return False

        for via_env in (True, False):
            worker_env = dict(os.environ, IMO_CONTEXT_MODE="worker" if via_env else "compact")
            command = ["./imo", "codex", "context", "--empty"]
            if not via_env:
                command.extend(["--mode", "worker"])
            worker = subprocess.run(
                command, cwd=ROOT, env=worker_env, capture_output=True, text=True, check=True,
            )
            worker_context = json.loads(worker.stdout)["hookSpecificOutput"]["additionalContext"]
            worker_stats = subprocess.run(
                command + ["--stats"], cwd=ROOT, env=worker_env,
                capture_output=True, text=True, check=True,
            )
            worker_payload = json.loads(worker_stats.stdout)
            if (
                worker_payload.get("mode") != "worker"
                or worker_payload.get("budget_chars") != 1400
                or worker_payload.get("total_chars") != len(worker_context)
                or len(worker_context) > 1400
            ):
                print("[imo verify] failed: worker context mode/budget", file=sys.stderr)
                return False
            for forbidden in (
                "Delegated Coding", "Project profile:", "User profile:",
                "Entrypoint:", "Cwd:", "Project root:",
            ):
                if forbidden in worker_context:
                    print(f"[imo verify] failed: worker context includes {forbidden}", file=sys.stderr)
                    return False
            if set(worker_payload.get("sections", {})) != {"base", "rules"}:
                print("[imo verify] failed: worker context section set", file=sys.stderr)
                return False
            worker_lines = worker_context.splitlines()
            worker_rules = [line for line in worker_lines if line.startswith("- ")]
            expected_worker_rules = [
                line for name, line in zip(rule_names, rule_summaries) if name != "Delegated Coding"
            ]
            if worker_rules != expected_worker_rules:
                print("[imo verify] failed: worker rule names/summaries differ from standard minus Delegated Coding", file=sys.stderr)
                return False
            if any(line.rstrip().endswith("...") for line in worker_lines):
                print("[imo verify] failed: worker context contains a truncated line", file=sys.stderr)
                return False
            directive = (
                "Delegated worker: follow the spec you were given; do not start workers "
                "or ask the user; end with the report."
            )
            if worker_lines[2] != directive:
                print("[imo verify] failed: worker directive must follow Mode", file=sys.stderr)
                return False
            long_cwd = "/" + "/".join(["p" * 50] * 8)
            long_worker = subprocess.run(
                [arg for arg in command if arg != "--empty"], cwd=ROOT,
                env=dict(worker_env, IMO_PROJECT_ROOT=long_cwd),
                input=json.dumps({"cwd": long_cwd}), capture_output=True, text=True, check=True,
            )
            long_context = json.loads(long_worker.stdout)["hookSpecificOutput"]["additionalContext"]
            if len(long_context) > 1400 or long_context.splitlines()[2] != directive:
                print("[imo verify] failed: long worker paths dropped directive or exceeded budget", file=sys.stderr)
                return False
        # Codex App workers cannot carry IMO_CONTEXT_MODE; their transcript's originator selects worker mode.
        with tempfile.TemporaryDirectory(prefix="imo-originator-") as raw:
            transcript = Path(raw) / "rollout.jsonl"
            app_env = {key: value for key, value in os.environ.items() if key != "IMO_CONTEXT_MODE"}
            for originator, expected in (("imo-delegate", "worker"), ("Codex Desktop", "standard")):
                transcript.write_text(json.dumps({
                    "type": "session_meta", "payload": {"originator": originator},
                }) + "\n", encoding="utf-8")
                stats = subprocess.run(
                    ["./imo", "codex", "context", "--stats"], cwd=ROOT, env=app_env,
                    input=json.dumps({"transcript_path": str(transcript)}),
                    capture_output=True, text=True, check=True,
                )
                if json.loads(stats.stdout).get("mode") != expected:
                    print(f"[imo verify] failed: originator {originator} did not select {expected} mode", file=sys.stderr)
                    return False
        for mode in ("tiny", "full"):
            for via_env in (True, False):
                command = ["./imo", "codex", "context", "--empty"]
                invalid_env = dict(os.environ, IMO_CONTEXT_MODE=mode if via_env else "standard")
                if not via_env:
                    command.extend(["--mode", mode])
                invalid_mode = subprocess.run(
                    command, cwd=ROOT, env=invalid_env,
                    capture_output=True, text=True, check=False,
                )
                source = "IMO_CONTEXT_MODE" if via_env else "--mode"
                if (
                    invalid_mode.returncode != 64
                    or f"{source} must be one of" not in invalid_mode.stderr
                    or invalid_mode.stdout
                ):
                    print(f"[imo verify] failed: {source} {mode} was not rejected", file=sys.stderr)
                    return False

        print("[imo verify] ok: profile and rule context injection")
        return True
    except Exception as exc:
        print(f"[imo verify] failed: profile and rule context injection: {exc}", file=sys.stderr)
        return False
