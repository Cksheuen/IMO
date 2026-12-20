"""Bounded-BFS context/worker state proofs, bounded budget property matrix,
and Persona-inspired repository privacy guard for `./imo verify`."""

from __future__ import annotations

from collections import deque
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

REPO_ROOT = Path(__file__).resolve().parents[4]
SCRIPTS_DIR = REPO_ROOT / ".imo" / "product" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import codex_context  # noqa: E402


# Persona-inspired repository privacy guard: prevents local paths, private IPs,
# internal company identifiers, or real secret tokens from entering tracked files.
_PRIVACY_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "local_user_path",
        re.compile(r"/Users/(?!example|user|alice|bob|test|you|\$|\[|<)[A-Za-z0-9._-]+"),
    ),
    (
        "private_ip",
        re.compile(r"\b(?:192\.168|10\.\d+|172\.(?:1[6-9]|2\d|3[01])|176\.122)\.\d+\.\d+\b"),
    ),
    (
        "secret_token",
        re.compile(r"\b(?:sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16})\b"),
    ),
    (
        "internal_org_marker",
        re.compile(r"\b(?:bytedance|bytedcli|hdtcli|ttmock|rspeedy|slardar|latam-c)\b", re.IGNORECASE),
    ),
]


def _check_repo_privacy() -> list[str]:
    proc = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "ls-files"],
        capture_output=True,
        text=True,
        check=True,
    )
    findings: list[str] = []
    this_file = ".imo/product/scripts/imo_verify/bfs_and_privacy_smoke.py"
    for rel in proc.stdout.splitlines():
        if not rel or rel == this_file:
            continue
        full = REPO_ROOT / rel
        if not full.is_file() or full.is_symlink():
            continue
        try:
            text = full.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            for label, pat in _PRIVACY_PATTERNS:
                match = pat.search(line)
                if match:
                    findings.append(f"{rel}:{lineno}: {label} ({match.group(0)})")
    return findings


def _check_context_mode_bfs() -> None:
    """Bounded-BFS over (cli_mode, env_mode, originator) precedence and isolation."""
    # Exact precedence lattice: cli --mode > IMO_CONTEXT_MODE > originator == imo-delegate > standard.
    cli_modes = (None, "compact", "standard", "worker")
    env_modes = (None, "compact", "standard", "worker")
    originators = (None, "codex-cli", codex_context.WORKER_ORIGINATOR)

    with tempfile.TemporaryDirectory(prefix="imo-bfs-ctx-") as tmp:
        transcript_paths: dict[str | None, str] = {}
        for orig in originators:
            if orig is None:
                transcript_paths[orig] = ""
                continue
            p = Path(tmp) / f"{orig}.jsonl"
            p.write_text(json.dumps({"payload": {"originator": orig}}) + "\n", encoding="utf-8")
            transcript_paths[orig] = str(p)

        # BFS over state transitions mutating one axis at a time to verify determinism & reachability.
        init = (None, None, None)
        visited = {init}
        queue = deque([init])
        seen_modes: set[str] = set()
        prev_env = os.environ.get("IMO_CONTEXT_MODE")
        try:
            while queue:
                c_mode, e_mode, orig = queue.popleft()
                args = ["--mode", c_mode] if c_mode else []
                if e_mode is None:
                    os.environ.pop("IMO_CONTEXT_MODE", None)
                else:
                    os.environ["IMO_CONTEXT_MODE"] = e_mode
                data = {"transcript_path": transcript_paths[orig]} if orig else {}
                resolved = codex_context._context_mode(args, data)
                seen_modes.add(resolved)

                expected = (
                    c_mode
                    or e_mode
                    or ("worker" if orig == codex_context.WORKER_ORIGINATOR else codex_context.DEFAULT_CONTEXT_MODE)
                )
                assert resolved == expected, f"mode mismatch for {(c_mode, e_mode, orig)}: {resolved!r} != {expected!r}"
                # Safety invariant: Codex App worker threads MUST receive lean worker mode when no override is set.
                if c_mode is None and e_mode is None and orig == codex_context.WORKER_ORIGINATOR:
                    assert resolved == "worker"

                for nxt in (
                    *((nm, e_mode, orig) for nm in cli_modes),
                    *((c_mode, nm, orig) for nm in env_modes),
                    *((c_mode, e_mode, no) for no in originators),
                ):
                    if nxt not in visited:
                        visited.add(nxt)
                        queue.append(nxt)
        finally:
            if prev_env is None:
                os.environ.pop("IMO_CONTEXT_MODE", None)
            else:
                os.environ["IMO_CONTEXT_MODE"] = prev_env

        assert len(visited) == len(cli_modes) * len(env_modes) * len(originators)
        assert seen_modes == {"compact", "standard", "worker"}


def _check_context_budget_properties() -> None:
    """Bounded deterministic property matrix for context budgets & worker rule isolation."""
    with tempfile.TemporaryDirectory(prefix="imo-prop-budget-") as tmp:
        fake_cwd = Path(tmp) / "repo"
        fake_cwd.mkdir()
        for mode in ("compact", "standard", "worker"):
            for empty_flag in (False, True):
                data = {"cwd": str(fake_cwd)}
                context, stats = codex_context._build_context_with_stats(data, mode)
                budget = codex_context.CONTEXT_MODE_BUDGETS[mode]
                assert len(context) <= budget, (
                    f"mode={mode} exceeded budget: {len(context)} > {budget}"
                )
                assert stats.get("mode") == mode
                if mode == "worker":
                    assert "delegated-coding" not in context, "worker context must exclude delegated-coding rule"
                    assert len(context) <= codex_context.CONTEXT_MODE_BUDGETS["standard"]
                _ = empty_flag


def _run_bfs_and_privacy_smoke() -> bool:
    print("[imo verify] bfs state-machine, budget properties, and repo privacy guard")
    try:
        _check_context_mode_bfs()
        _check_context_budget_properties()
        privacy_findings = _check_repo_privacy()
        if privacy_findings:
            print("[imo verify] privacy guard FAILED:", file=sys.stderr)
            for item in privacy_findings[:20]:
                print(f"  - {item}", file=sys.stderr)
            return False
    except Exception as exc:  # noqa: BLE001
        print(f"[imo verify] bfs/privacy smoke failed: {exc}", file=sys.stderr)
        return False
    print("[imo verify] ok: bfs state-machine, budget properties, and repo privacy guard")
    return True


if __name__ == "__main__":
    raise SystemExit(0 if _run_bfs_and_privacy_smoke() else 1)
