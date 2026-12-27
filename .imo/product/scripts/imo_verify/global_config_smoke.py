"""Smoke coverage for global configuration diagnostics."""

from __future__ import annotations

from datetime import date, timedelta
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import codex_context

from .runner import ROOT


SCRIPT = ".imo/product/scripts/global_config.py"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _run(
    global_root: Path, codex_root: Path, *args: str
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            SCRIPT,
            *args,
            "--global-root",
            str(global_root),
            "--codex-root",
            str(codex_root),
            "--claude-home",
            str(codex_root.parent / (codex_root.name + "-claude")),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def _assert_installed(global_root: Path, codex_root: Path) -> None:
    proc = _run(global_root, codex_root, "install", "--apply", "--force")
    assert proc.returncode == 0, f"install failed: {proc.stderr}"

    proc = _run(global_root, codex_root, "status", "--json")
    assert proc.returncode == 0, f"status failed: {proc.stderr}"
    payload = json.loads(proc.stdout)
    assert payload["healthy"] is True, "status reports unhealthy"
    assert set(payload["states"].values()) == {"present"}, "states not all present"
    instructions = (global_root / 'install/codex/AGENTS.md').read_text(encoding='utf-8')
    assert 'no `<imo-context>` block, tell the user once' in instructions and 'Codex `/hooks` -> trust it' in instructions
    assert "claude_codex_bridge" not in payload, "retired Claude/Codex bridge status leaked into diagnostics"

    ownership = json.loads(
        (global_root / "install/codex/ownership.json").read_text(encoding="utf-8")
    )
    assert "claude_to_codex_sync" not in ownership, "retired Claude sync marker leaked into ownership"
    assert "mcp_bridge" not in ownership, "retired bridge marker leaked into ownership"

    proc = _run(global_root, codex_root, "doctor", "--json")
    assert proc.returncode == 0, f"doctor failed: {proc.stderr}"
    assert all(counts == {'sessions': 0, 'sessions_with_context': 0}
               for counts in json.loads(proc.stdout)['context_reach'].values()), 'doctor escaped isolated host roots'


def _assert_context_reach(base: Path) -> None:
    global_root, codex_root = base / 'global', base / 'codex'
    _assert_installed(global_root, codex_root)
    claude_root = base / 'codex-claude'
    today = date.today()
    block = '<imo-context>fixture context</imo-context>'
    histories = []
    for host, root in (('codex', codex_root), ('claude', claude_root)):
        for index in range(6):
            stamp = (today if index < 5 else today - timedelta(days=9)).isoformat() + 'T12:00:00Z'
            if host == 'codex':
                rows = [{'type': 'session_meta', 'timestamp': stamp,
                         'payload': {'id': f'reach-{index}', 'source': 'cli', 'cwd': str(base), 'timestamp': stamp}}]
                if index == 0:
                    rows.append({'type': 'response_item', 'payload': {'type': 'message', 'role': 'developer',
                                 'content': [{'type': 'input_text', 'text': block}]}})
                path = root / 'sessions' / f'reach-{index}.jsonl'
            else:
                rows = [{'type': 'user', 'timestamp': stamp, 'cwd': str(base), 'message': {'content': block}}]
                path = root / 'projects/sample' / f'reach-{index}.jsonl'
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(''.join(json.dumps(row) + '\n' for row in rows))
            histories.append(path)
    before = {path: (path.stat().st_mtime_ns, _sha(path)) for path in histories}
    doctor = _run(global_root, codex_root, 'doctor', '--json')
    assert doctor.returncode == 0, doctor.stderr
    payload = json.loads(doctor.stdout)
    assert set(payload['states'].values()) == {'present'}
    assert payload['healthy'] is True and payload['issues'] == []
    assert payload['context_reach'] == {'claude': {'sessions': 5, 'sessions_with_context': 5},
                                        'codex': {'sessions': 5, 'sessions_with_context': 1}}
    warning = 'Warning: codex/main context reach 1/5 (20%); check Codex /hooks trust.'
    assert payload['context_warnings'] == [warning]
    assert payload['context_window'] == {'since': (today - timedelta(days=7)).isoformat(), 'until': today.isoformat()}
    text_doctor = _run(global_root, codex_root, 'doctor')
    assert text_doctor.returncode == 0, text_doctor.stderr
    text = text_doctor.stdout
    assert 'Context reach (last 7 days): codex/main 1/5' in text
    assert 'Context reach (last 7 days): claude/main 5/5' in text
    assert warning in text
    assert 'issues: none' in text and 'healthy: yes' in text
    status = json.loads(_run(global_root, codex_root, 'status', '--json').stdout)
    assert status['healthy'] is True and 'context_reach' not in status
    claude_only = _run(global_root, codex_root, 'doctor', '--host', 'claude', '--json')
    assert claude_only.returncode == 0
    assert set(json.loads(claude_only.stdout)['context_reach']) == {'claude'}
    assert {path: (path.stat().st_mtime_ns, _sha(path)) for path in histories} == before


def _assert_managed_block_boundary(global_root: Path, codex_root: Path) -> None:
    agents = global_root / "install/codex/AGENTS.md"
    manifest = global_root / "install/managed-hashes.json"

    user_prefix = "# User-owned instruction\n\n"
    agents.write_text(user_prefix + agents.read_text(), encoding="utf-8")

    status = _run(global_root, codex_root, "status", "--json")
    assert status.returncode == 0, "status rc for user content"
    data = json.loads(status.stdout)
    assert data["states"]["codex_instructions"] == "present", "user content caused drift"

    install = _run(global_root, codex_root, "install", "--apply")
    assert install.returncode == 0, f"managed update refused user content: {install.stderr}"
    assert agents.read_text(encoding="utf-8").startswith(user_prefix), "user content was overwritten"

    agents.write_text(
        agents.read_text(encoding="utf-8").replace("Codex-owned", "Codex-OWNED", 1),
        encoding="utf-8",
    )

    status = _run(global_root, codex_root, "status", "--json")
    assert status.returncode == 0, "status rc"
    data = json.loads(status.stdout)
    state = data["states"]["codex_instructions"]
    assert state == "conflict", "managed block mutation was not isolated"

    doctor = _run(global_root, codex_root, "doctor", "--json")
    assert doctor.returncode == 1, "doctor rc"

    agents_sha = _sha(agents)
    manifest_sha = _sha(manifest)

    install = _run(global_root, codex_root, "install")
    assert install.returncode == 1, "install rc"
    assert "refused" in install.stderr, "install refused"
    assert _sha(agents) == agents_sha, "agents changed"
    assert _sha(manifest) == manifest_sha, "manifest changed"


def _assert_uninstall_preserves_user_content(global_root: Path, codex_root: Path) -> None:
    _assert_installed(global_root, codex_root)
    agents = global_root / "install/codex/AGENTS.md"
    prefix = "# Keep me after uninstall\n\n"
    agents.write_text(prefix + agents.read_text(encoding="utf-8"), encoding="utf-8")
    install = _run(global_root, codex_root, "install", "--apply")
    assert install.returncode == 0, "failed to record external instruction content"

    uninstall = _run(global_root, codex_root, "uninstall", "--apply")
    assert uninstall.returncode == 0, f"uninstall failed: {uninstall.stderr}"
    assert agents.is_file(), "external instruction content was deleted"
    text = agents.read_text(encoding="utf-8")
    assert text == prefix, "managed block was not removed cleanly"


def _assert_both_hosts(base: Path) -> None:
    base = base.resolve()
    global_root, codex_root = base / "global", base / "codex"
    claude = base / "codex-claude"
    claude.mkdir(parents=True)
    other = {"hooks": [{"type": "command", "command": "echo unrelated"}]}
    settings = {"theme": "dark", "hooks": {"SessionStart": [other], "UserPromptSubmit": []}}
    (claude / "settings.json").write_text(json.dumps(settings))
    codex_root.mkdir()
    command = str(global_root / "hooks/codex-context.sh")
    (codex_root / "hooks.json").write_text(json.dumps({"hooks": {"UserPromptSubmit": [
        {"hooks": [{"type": "command", "command": command}, {"type": "command", "command": "echo prompt"}]}]}}))
    proc = _run(global_root, codex_root, "install", "--host", "both", "--apply")
    assert proc.returncode == 0, proc.stderr
    expected_skills = {
        m["name"]
        for m in json.loads((ROOT / ".imo/product/skills/modules.json").read_text(encoding="utf-8"))["modules"]
        if m.get("default_enabled")
    }
    for root in (codex_root, claude):
        installed = list((root / "skills").iterdir())
        assert {path.name for path in installed} == expected_skills
        assert all(path.is_symlink() for path in installed)
    hooks = json.loads((codex_root / "hooks.json").read_text())["hooks"]
    assert hooks["SessionStart"][0]["hooks"][0]["command"] == command
    assert hooks["UserPromptSubmit"] == [{"hooks": [{"type": "command", "command": "echo prompt"}]}]
    assert (codex_root / "imo-worker.config.toml").is_file()
    assert not (claude / "CLAUDE.md").exists()
    assert _run(global_root, codex_root, "doctor", "--json").returncode == 0
    manifest_path = global_root / "install/managed-hashes.json"
    manifest = json.loads(manifest_path.read_text())
    assert manifest["codex_hooks"]["event"] == "SessionStart"
    for host, root in (("codex", codex_root), ("claude", claude)):
        target = ROOT / ".imo/product/skills/retired-test-skill"
        link = root / "skills/retired-test-skill"
        link.symlink_to(target)
        manifest[host + "_skills"][link.name] = {"target": str(target), "previous": None}
    manifest_path.write_text(json.dumps(manifest))
    doctor = _run(global_root, codex_root, "doctor", "--json")
    assert doctor.returncode == 1
    data = json.loads(doctor.stdout)
    assert data["states"]["codex_skill_projections"] == "stale"
    assert data["states"]["claude_skill_projections"] == "stale"
    assert any("retired-test-skill" in issue for issue in data["issues"])
    assert _run(global_root, codex_root, "install", "--apply").returncode == 0
    for root in (codex_root, claude):
        assert not (root / "skills/retired-test-skill").is_symlink()
    assert _run(global_root, codex_root, "doctor", "--json").returncode == 0
    profile = codex_root / "imo-worker.config.toml"
    # Codex writes its own state into the active profile; that must stay healthy and kept.
    profile.write_text(profile.read_text() + '\n[tui.model_availability_nux]\n"some-model" = 4\n')
    assert _run(global_root, codex_root, "doctor", "--json").returncode == 0
    assert _run(global_root, codex_root, "install", "--apply").returncode == 0
    assert "[tui.model_availability_nux]" in profile.read_text()
    original = profile.read_text()
    profile.write_text("# user modified\n")
    assert _run(global_root, codex_root, "install", "--apply").returncode == 1
    assert _run(global_root, codex_root, "uninstall", "--apply").returncode == 1
    profile.write_text(original)
    proc = _run(global_root, codex_root, "uninstall", "--apply")
    assert proc.returncode == 0, proc.stderr
    for root in (codex_root, claude):
        assert not list((root / "skills").iterdir())
    assert not profile.exists()
    assert json.loads((claude / "settings.json").read_text()) == settings
    assert "SessionStart" not in json.loads((codex_root / "hooks.json").read_text())["hooks"]
    env = {**os.environ, "IMO_GLOBAL_ROOT": str(global_root), "CODEX_HOME": str(codex_root), "CLAUDE_HOME": str(claude)}
    proc = subprocess.run(["./imo", "codex", "context", "--event", "SessionStart", "--empty"], cwd=ROOT, env=env, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout)["hookSpecificOutput"]["hookEventName"] == "SessionStart"


def _assert_host_boundaries(base: Path) -> None:
    base = base.resolve()
    global_root, codex = base / "global", base / "codex"
    claude = base / "codex-claude"
    claude.mkdir(parents=True)
    settings = claude / "settings.json"
    settings.write_text("invalid JSON")
    assert _run(global_root, codex, "install", "--apply").returncode == 1
    assert not global_root.exists() and not codex.exists()
    settings.write_text("{}")
    proc = _run(global_root, codex, "install", "--host", "claude", "--apply")
    assert proc.returncode == 0, proc.stderr
    assert not codex.exists()
    data = json.loads(_run(global_root, codex, "doctor", "--json").stdout)
    assert data["healthy"] and data["hosts"] == ["claude"]
    assert not any(key.startswith("codex") for key in data["states"])
    assert _run(global_root, codex, "install", "--host", "codex", "--apply").returncode == 0
    assert _run(global_root, codex, "uninstall", "--host", "claude", "--apply").returncode == 0
    data = json.loads(_run(global_root, codex, "doctor", "--json").stdout)
    assert data["healthy"] and data["hosts"] == ["codex"]
    # Simulate an old manifest and a pre-SessionStart hook registration.
    manifest_path = global_root / "install/managed-hashes.json"
    manifest = json.loads(manifest_path.read_text())
    manifest.pop("hosts")
    manifest["schema_version"] = 4
    manifest["codex_hooks"]["event"] = "UserPromptSubmit"
    manifest_path.write_text(json.dumps(manifest))
    hooks_path = codex / "hooks.json"
    hooks = json.loads(hooks_path.read_text())
    hooks["hooks"]["UserPromptSubmit"] = hooks["hooks"].pop("SessionStart")
    hooks_path.write_text(json.dumps(hooks))
    doctor = _run(global_root, codex, "doctor", "--json")
    assert doctor.returncode == 1
    data = json.loads(doctor.stdout)
    assert data["hosts"] == ["codex"]
    assert data["states"]["codex_hook_registration"] == "stale"
    assert _run(global_root, codex, "install", "--host", "codex", "--apply").returncode == 0
    assert "UserPromptSubmit" not in json.loads(hooks_path.read_text())["hooks"]
    # Retired projections restore the original symlink, including dangling links.
    manifest = json.loads(manifest_path.read_text())
    link = codex / "skills/retired"
    target = ROOT / ".imo/product/skills/retired"
    link.symlink_to(target)
    manifest["codex_skills"]["retired"] = {"target": str(target), "previous": {"kind": "symlink", "target": "../original"}}
    manifest_path.write_text(json.dumps(manifest))
    assert _run(global_root, codex, "install", "--host", "codex", "--apply").returncode == 0
    assert os.readlink(link) == "../original"
    assert _run(global_root, codex, "uninstall", "--apply").returncode == 0
    assert os.readlink(link) == "../original"


def _assert_mounted_and_standard_lines(base: Path) -> None:
    base = base.resolve()
    global_root, codex_root = base / "global", base / "codex"
    std_path = global_root / "runtime/context/standard.lines"

    # Dry-run must not write manifest or standard.lines.
    dry = _run(global_root, codex_root, "install", "--mounted-by", "eva")
    assert dry.returncode == 0, dry.stderr
    assert "mounted_by: eva" in dry.stdout
    assert not std_path.exists(), "dry-run wrote standard.lines"

    # Mounted install records mounted_by and writes standard.lines.
    mounted = _run(global_root, codex_root, "install", "--host", "both", "--mounted-by", "eva", "--apply")
    assert mounted.returncode == 0, mounted.stderr
    manifest = json.loads((global_root / "install/managed-hashes.json").read_text(encoding="utf-8"))
    assert manifest.get("mounted_by") == "eva", "manifest missing mounted_by"
    assert std_path.is_file(), "install --apply did not write standard.lines"
    lines = [line for line in std_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(lines) >= 5, f"expected >=5 standard lines from rules.json, got {len(lines)}"
    assert all(not line.startswith(("- ", "<imo-context>", "Active IMO rules:", "User profile:")) for line in lines)

    status = json.loads(_run(global_root, codex_root, "status", "--json").stdout)
    assert status["healthy"] is True
    assert status["mounted_by"] == "eva"
    assert status["standard_lines_path"] == str(std_path)
    assert status["standard_lines_count"] == len(lines)

    # Profile update via IMO_HOME regenerates standard.lines with stripped preference lines.
    env = {k: v for k, v in os.environ.items() if k != "IMO_GLOBAL_ROOT"}
    env["IMO_HOME"] = str(global_root)
    update = subprocess.run(
        [
            "./imo", "learning", "profile", "update",
            "--summary", "Prefer direct verifiable answers.",
            "--communication", "Keep replies concise and evidence-backed.",
            "--workflow", "Confirm before outward publish.",
        ],
        cwd=ROOT, env=env, capture_output=True, text=True, check=False,
    )
    assert update.returncode == 0, update.stderr
    updated_lines = [line for line in std_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert "Prefer direct verifiable answers." in updated_lines
    assert "Keep replies concise and evidence-backed." in updated_lines
    assert "Confirm before outward publish." in updated_lines
    assert all(not line.endswith(":") and not line.startswith("- ") for line in updated_lines)
    status_after_profile = json.loads(_run(global_root, codex_root, "status", "--json").stdout)
    assert status_after_profile["standard_lines_count"] == len(updated_lines)

    # Re-installing without --mounted-by clears mounted_by back to standalone mode.
    standalone = _run(global_root, codex_root, "install", "--host", "both", "--apply")
    assert standalone.returncode == 0, standalone.stderr
    manifest_after = json.loads((global_root / "install/managed-hashes.json").read_text(encoding="utf-8"))
    assert "mounted_by" not in manifest_after, "standalone reinstall kept mounted_by"
    status_standalone = json.loads(_run(global_root, codex_root, "status", "--json").stdout)
    assert status_standalone["healthy"] is True
    assert status_standalone["mounted_by"] is None
    assert status_standalone["standard_lines_count"] == len(updated_lines)

    # Empty --mounted-by is rejected.
    bad = _run(global_root, codex_root, "install", "--mounted-by", "   ", "--apply")
    assert bad.returncode == 1

    # Reusable helper works directly on an isolated root.
    helper_root = base / "helper-root"
    written_path, written_lines = codex_context.write_standard_lines(global_root=helper_root)
    assert written_path == helper_root / "runtime/context/standard.lines"
    assert written_path.is_file() and len(written_lines) >= 5


def _run_global_config_smoke() -> bool:
    print("[imo verify] global config diagnostics")
    try:
        with tempfile.TemporaryDirectory(prefix="imo-global-config-smoke-") as raw:
            base = Path(raw)
            global_root = base / "global"
            codex_root = base / "codex"
            _assert_both_hosts(base / "both")
            _assert_host_boundaries(base / "boundaries")
            _assert_context_reach(base / "reach")
            _assert_mounted_and_standard_lines(base / "mounted")
            _assert_installed(global_root, codex_root)
            _assert_managed_block_boundary(global_root, codex_root)
            _assert_uninstall_preserves_user_content(
                base / "global-uninstall", base / "codex-uninstall"
            )
        print("ok")
        return True
    except Exception as exc:
        print(f"failed: {exc}", file=sys.stderr)
        return False
