"""Bounded-BFS context/worker state proofs, bounded budget property matrix,
and Persona-inspired repository privacy guard for `./imo verify`."""

from __future__ import annotations

import ast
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


# Persona-inspired monotonic surface size ratchet (prevents silent rule/skill prompt bloat
# and forbids silently raising or removing ratchet ceilings against a trusted git base).
_SURFACE_RATCHET_LIMITS: dict[str, int] = {
    "max_rule_file_chars": 8200,
    "max_skill_entrypoint_chars": 6000,
    "max_total_rules_chars": 39000,
    "max_total_skills_chars": 21000,
}


def _evaluate_surface_ratchet(
    rule_sizes: dict[str, int],
    skill_sizes: dict[str, int],
    limits: dict[str, int],
    base_limits: dict[str, int] | None = None,
) -> list[str]:
    violations: list[str] = []
    if base_limits:
        for key, base_val in sorted(base_limits.items()):
            if key not in limits:
                violations.append(f"ratchet ceiling removed for {key} (base={base_val})")
            elif limits[key] > base_val:
                violations.append(f"ratchet ceiling raised for {key}: {base_val} -> {limits[key]}")
    max_rule = limits.get("max_rule_file_chars")
    if max_rule is not None:
        for name, size in sorted(rule_sizes.items()):
            if size > max_rule:
                violations.append(f"rule {name} exceeds ceiling: {size} > {max_rule}")
    max_skill = limits.get("max_skill_entrypoint_chars")
    if max_skill is not None:
        for name, size in sorted(skill_sizes.items()):
            if size > max_skill:
                violations.append(f"skill {name} exceeds ceiling: {size} > {max_skill}")
    total_rules = sum(rule_sizes.values())
    max_total_rules = limits.get("max_total_rules_chars")
    if max_total_rules is not None and total_rules > max_total_rules:
        violations.append(f"total rules chars exceeds ceiling: {total_rules} > {max_total_rules}")
    total_skills = sum(skill_sizes.values())
    max_total_skills = limits.get("max_total_skills_chars")
    if max_total_skills is not None and total_skills > max_total_skills:
        violations.append(f"total skill entrypoints chars exceeds ceiling: {total_skills} > {max_total_skills}")
    return violations


def _parse_surface_ratchet_limits(source: str) -> dict[str, int] | None:
    """Extract _SURFACE_RATCHET_LIMITS via Python AST so formatting/quote/underscore variants cannot bypass it."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    for node in tree.body:
        target_names: list[str] = []
        value_node = None
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            target_names = [node.target.id]
            value_node = node.value
        elif isinstance(node, ast.Assign):
            target_names = [t.id for t in node.targets if isinstance(t, ast.Name)]
            value_node = node.value
        if "_SURFACE_RATCHET_LIMITS" in target_names and value_node is not None:
            try:
                val = ast.literal_eval(value_node)
            except (ValueError, SyntaxError):
                return None
            if isinstance(val, dict) and val and all(
                isinstance(k, str) and isinstance(v, int) and not isinstance(v, bool)
                for k, v in val.items()
            ):
                return val
            return None
    return None


def _git_output(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(REPO_ROOT), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def _read_trusted_base_ratchet_limits(base_ref: str, *, strict: bool) -> dict[str, int] | None:
    if not base_ref or base_ref.startswith("-"):
        raise AssertionError(f"invalid IMO_RATCHET_BASE ref: {base_ref!r}")
    rev = _git_output(["rev-parse", "--verify", f"{base_ref}^{{commit}}"])
    if rev.returncode != 0:
        if strict:
            raise AssertionError(f"IMO_RATCHET_BASE {base_ref!r} could not be resolved in git")
        return None
    commit_sha = rev.stdout.strip()
    this_file = ".imo/product/scripts/imo_verify/bfs_and_privacy_smoke.py"
    proc = _git_output(["show", f"{commit_sha}:{this_file}"])
    if proc.returncode != 0:
        return None
    parsed = _parse_surface_ratchet_limits(proc.stdout)
    if parsed is None and "_SURFACE_RATCHET_LIMITS" in proc.stdout:
        raise AssertionError(f"failed to parse _SURFACE_RATCHET_LIMITS from trusted base {base_ref!r}")
    return parsed


def _resolve_trusted_base_limits() -> dict[str, int] | None:
    explicit = os.environ.get("IMO_RATCHET_BASE", "").strip()
    if explicit:
        return _read_trusted_base_ratchet_limits(explicit, strict=True)

    candidate_commits: list[str] = ["HEAD"]
    gh_base = os.environ.get("GITHUB_BASE_REF", "").strip()
    merge_targets = [f"origin/{gh_base}"] if gh_base else []
    merge_targets.extend(["origin/imo-lean-usage", "origin/main", "main"])
    for target in merge_targets:
        if not target or target.startswith("-"):
            continue
        mb = _git_output(["merge-base", "HEAD", target])
        if mb.returncode == 0 and mb.stdout.strip():
            sha = mb.stdout.strip()
            if sha not in candidate_commits:
                candidate_commits.append(sha)

    merged: dict[str, int] = {}
    for ref in candidate_commits:
        limits = _read_trusted_base_ratchet_limits(ref, strict=False)
        if not limits:
            continue
        for key, val in limits.items():
            merged[key] = min(merged[key], val) if key in merged else val
    return merged or None


def _check_prompt_surface_ratchet() -> None:
    """Enforce monotonic size ceilings on rules/SKILL.md entrypoints + anti-vacuity probe."""
    rules_dir = REPO_ROOT / ".imo" / "product" / "rules"
    skills_dir = REPO_ROOT / ".imo" / "product" / "skills"
    rule_sizes = {
        p.name: len(p.read_text(encoding="utf-8"))
        for p in sorted(rules_dir.glob("*.md"))
        if p.is_file()
    }
    skill_sizes = {
        p.parent.name: len(p.read_text(encoding="utf-8"))
        for p in sorted(skills_dir.glob("*/SKILL.md"))
        if p.is_file()
    }
    assert rule_sizes, "expected non-empty rule inventory"
    assert skill_sizes, "expected non-empty skill entrypoint inventory"

    base_limits = None
    if os.environ.get("IMO_ALLOW_RATCHET_UPDATE") != "1":
        base_limits = _resolve_trusted_base_limits()

    violations = _evaluate_surface_ratchet(rule_sizes, skill_sizes, _SURFACE_RATCHET_LIMITS, base_limits)
    assert not violations, "prompt surface ratchet failed: " + "; ".join(violations)

    # Anti-vacuity probes (Probe_Reached): confirm AST parser, bloat detection, raise/delete detection, and fail-closed ref check.
    self_parsed = _parse_surface_ratchet_limits(Path(__file__).read_text(encoding="utf-8"))
    assert self_parsed == _SURFACE_RATCHET_LIMITS, "AST parser failed to recover _SURFACE_RATCHET_LIMITS from source"
    variant_parsed = _parse_surface_ratchet_limits("_SURFACE_RATCHET_LIMITS = {'max_rule_file_chars': 8_200} # }\n")
    assert variant_parsed == {"max_rule_file_chars": 8200}, "AST parser failed on valid Python literal variants"

    assert any(
        "_probe_rule" in v
        for v in _evaluate_surface_ratchet(
            {**rule_sizes, "_probe_rule.md": _SURFACE_RATCHET_LIMITS["max_rule_file_chars"] + 1},
            skill_sizes,
            _SURFACE_RATCHET_LIMITS,
        )
    ), "ratchet probe failed to catch bloated rule file"
    assert any(
        "_probe_bloat" in v
        for v in _evaluate_surface_ratchet(
            rule_sizes,
            {**skill_sizes, "_probe_bloat": _SURFACE_RATCHET_LIMITS["max_skill_entrypoint_chars"] + 1},
            _SURFACE_RATCHET_LIMITS,
        )
    ), "ratchet probe failed to catch bloated SKILL.md"
    assert any(
        "total rules chars" in v
        for v in _evaluate_surface_ratchet(
            rule_sizes,
            skill_sizes,
            {**_SURFACE_RATCHET_LIMITS, "max_total_rules_chars": sum(rule_sizes.values()) - 1},
        )
    ), "ratchet probe failed to catch total rules bloat"
    assert any(
        "total skill entrypoints chars" in v
        for v in _evaluate_surface_ratchet(
            rule_sizes,
            skill_sizes,
            {**_SURFACE_RATCHET_LIMITS, "max_total_skills_chars": sum(skill_sizes.values()) - 1},
        )
    ), "ratchet probe failed to catch total skills bloat"
    assert any(
        "ratchet ceiling raised" in v
        for v in _evaluate_surface_ratchet(
            rule_sizes,
            skill_sizes,
            {**_SURFACE_RATCHET_LIMITS, "max_skill_entrypoint_chars": _SURFACE_RATCHET_LIMITS["max_skill_entrypoint_chars"] + 1},
            base_limits=_SURFACE_RATCHET_LIMITS,
        )
    ), "ratchet probe failed to catch raised ceiling"
    reduced_limits = {k: v for k, v in _SURFACE_RATCHET_LIMITS.items() if k != "max_total_skills_chars"}
    assert any(
        "ratchet ceiling removed" in v
        for v in _evaluate_surface_ratchet(
            rule_sizes,
            skill_sizes,
            reduced_limits,
            base_limits=_SURFACE_RATCHET_LIMITS,
        )
    ), "ratchet probe failed to catch removed ceiling key"
    for bad_ref in ("--flag-injection", "nonexistent-ref-0000000000"):
        try:
            _read_trusted_base_ratchet_limits(bad_ref, strict=True)
            raise AssertionError(f"strict base check failed to reject {bad_ref!r}")
        except AssertionError as exc:
            if "failed to reject" in str(exc):
                raise


def _run_bfs_and_privacy_smoke() -> bool:
    print("[imo verify] bfs state-machine, budget properties, surface ratchet, and repo privacy guard")
    try:
        _check_context_mode_bfs()
        _check_context_budget_properties()
        _check_prompt_surface_ratchet()
        privacy_findings = _check_repo_privacy()
        if privacy_findings:
            print("[imo verify] privacy guard FAILED:", file=sys.stderr)
            for item in privacy_findings[:20]:
                print(f"  - {item}", file=sys.stderr)
            return False
    except Exception as exc:  # noqa: BLE001
        print(f"[imo verify] bfs/privacy smoke failed: {exc}", file=sys.stderr)
        return False
    print("[imo verify] ok: bfs state-machine, budget properties, surface ratchet, and repo privacy guard")
    return True


if __name__ == "__main__":
    raise SystemExit(0 if _run_bfs_and_privacy_smoke() else 1)
