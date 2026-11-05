from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from .runner import ROOT


def _run_global_project_scope_smoke() -> bool:
    print("[imo verify] global/project scope behavior")
    global_root = Path(tempfile.mkdtemp(prefix="imo-global-root-"))
    codex_root = Path(tempfile.mkdtemp(prefix="imo-codex-root-"))
    try:
        custom_hook = global_root / "hooks/codex-context.sh"
        custom_hook.parent.mkdir(parents=True, exist_ok=True)
        custom_hook.write_text("#!/usr/bin/env bash\necho custom\n", encoding="utf-8")
        conflict = subprocess.run(
            [
                "./imo", "global", "install",
                "--global-root", str(global_root),
                "--codex-root", str(codex_root),
                "--claude-home", str(global_root / "claude"),
                "--apply",
            ],
            cwd=ROOT,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        if conflict.returncode == 0 or "refused to overwrite unmanaged file" not in conflict.stderr:
            print("[imo verify] failed: global install conflict guard", file=sys.stderr)
            if conflict.stderr:
                print(conflict.stderr, file=sys.stderr)
            return False

        installed = subprocess.run(
            [
                "./imo", "global", "install",
                "--global-root", str(global_root),
                "--codex-root", str(codex_root),
                "--claude-home", str(global_root / "claude"),
                "--apply", "--force",
            ],
            cwd=ROOT,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        installed_skill = codex_root / "skills/brainstorm"
        hooks_file = codex_root / "hooks.json"
        agents_link = codex_root / "AGENTS.md"
        agents_file = global_root / "install/codex/AGENTS.md"
        ownership_marker = global_root / "install/codex/ownership.json"
        if (
            installed.returncode != 0
            or not (global_root / "hooks/codex-context.sh").is_file()
            or not installed_skill.is_symlink()
            or not agents_link.is_symlink()
            or agents_link.resolve() != agents_file.resolve()
            or not agents_file.is_file()
            or not ownership_marker.is_file()
            or "codex-context.sh" not in hooks_file.read_text(encoding="utf-8")
        ):
            print("[imo verify] failed: global install shim", file=sys.stderr)
            if installed.stderr:
                print(installed.stderr, file=sys.stderr)
            return False

        hook = global_root / "hooks/codex-context.sh"
        fake_bin = global_root / "bin"
        fake_bin.mkdir(parents=True, exist_ok=True)
        fake_imo = fake_bin / "imo"
        fake_imo.write_text("#!/usr/bin/env bash\necho imo-called \"$@\"\n", encoding="utf-8")
        fake_imo.chmod(0o755)
        hook_env = os.environ.copy()
        hook_env["PATH"] = f"{fake_bin}{os.pathsep}{hook_env.get('PATH', '')}"
        hook_workdir = global_root / "hook-work"
        hook_workdir.mkdir()
        hook_called = subprocess.run(
            [str(hook)],
            cwd=hook_workdir,
            env=hook_env,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        if hook_called.returncode != 0 or "imo-called codex context" not in hook_called.stdout:
            print("[imo verify] failed: global hook did not call imo", file=sys.stderr)
            return False

        local_codex = hook_workdir / ".codex"
        local_codex.mkdir()
        (local_codex / "hooks.json").write_text('{"command":"./imo codex context"}\n', encoding="utf-8")
        hook_skipped = subprocess.run(
            [str(hook)],
            cwd=hook_workdir,
            env=hook_env,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        if hook_skipped.returncode != 0 or hook_skipped.stdout.strip():
            print("[imo verify] failed: global hook did not skip local IMO hook", file=sys.stderr)
            return False

        print("[imo verify] ok: global/project scope behavior")
        return True
    except Exception as exc:
        print(f"[imo verify] failed: global/project scope behavior: {exc}", file=sys.stderr)
        return False
    finally:
        shutil.rmtree(global_root, ignore_errors=True)
        shutil.rmtree(codex_root, ignore_errors=True)
