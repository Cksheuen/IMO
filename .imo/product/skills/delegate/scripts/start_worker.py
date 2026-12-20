#!/usr/bin/env python3
"""Start a Codex worker in Herdr (or as a Codex App thread with --app) without trusting hooks."""

from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import time

_monotonic = time.monotonic
_sleep = time.sleep


class _PaneBusyError(RuntimeError):
    """The target pane has not become an available shell yet."""


def _config_string(codex_root: Path, key: str, table: str | None = None) -> str | None:
    # Python 3.9 has no tomllib; read one double-quoted value at the top level or in one [table].
    try:
        config = (codex_root / "config.toml").open(encoding="utf-8")
    except FileNotFoundError:
        return None
    current = None
    with config:
        for line in config:
            line = line.strip()
            if line.startswith("["):
                header = re.fullmatch(r"\[([^\[\]]+)\]\s*(?:#.*)?", line)
                current = header.group(1).strip() if header else ""
                continue
            match = re.fullmatch(re.escape(key) + r'\s*=\s*("(?:[^"\\]|\\.)*")\s*(?:#.*)?', line)
            if match and current == table:
                return json.loads(match.group(1))
    return None


def _default_permissions(codex_root: Path) -> str | None:
    return _config_string(codex_root, "default_permissions")


def _provider_api_key(codex_root: Path) -> str | None:
    # API-key login with no stored key makes the Codex CLI exit with "API key auth is missing a key"
    # even when the active provider carries its own bearer token; hand that token over as CODEX_API_KEY.
    if os.environ.get("CODEX_API_KEY") or os.environ.get("OPENAI_API_KEY"):
        return None
    try:
        auth = json.loads((codex_root / "auth.json").read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return None
    if not isinstance(auth, dict) or auth.get("auth_mode") != "apikey" or auth.get("OPENAI_API_KEY"):
        return None
    provider = _config_string(codex_root, "model_provider")
    if not provider:
        return None
    return _config_string(codex_root, "experimental_bearer_token", f"model_providers.{provider}")


def _sandbox(codex_root: Path, read_only: bool) -> tuple[dict, str | None, str]:
    """Config overrides, sandbox mode and label that keep a configured permission profile."""
    permissions = _default_permissions(codex_root)
    if not permissions:
        mode = "read-only" if read_only else "workspace-write"
        return {}, mode, mode
    if not read_only:
        return {}, None, f"profile:{permissions}"
    if permissions.startswith(":"):
        return {"default_permissions": ":read-only"}, None, "read-only"
    key = permissions if re.fullmatch(r"[A-Za-z0-9_-]+", permissions) else json.dumps(permissions, ensure_ascii=False)
    return {f"permissions.{key}.extends": ":read-only"}, None, f"profile:{permissions}:read-only"


def _start_app(args: argparse.Namespace, extra: list[str]) -> int:
    import codex_app

    codex_root = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser()
    config, sandbox_mode, sandbox = _sandbox(codex_root, args.read_only)
    config.update(codex_app.worker_config(codex_root))
    if args.effort:
        config["model_reasoning_effort"] = args.effort
    roots = extra[1::2]
    if extra[::2] != ["--add-dir"] * len(roots) or len(roots) * 2 != len(extra):
        print("start_worker: --app accepts only `-- --add-dir <dir>` extras", file=sys.stderr)
        return 2
    if roots:
        config["sandbox_workspace_write.writable_roots"] = [str(Path(root).expanduser().resolve()) for root in roots]
    started = codex_app.start_thread(
        codex_root, name=args.name, cwd=args.cwd, model=args.model, sandbox=sandbox_mode,
        config=config, deadline=_monotonic() + args.timeout,
    )
    thread_id = started["thread"]["id"]
    print(json.dumps({
        "name": args.name, "thread_id": thread_id, "model": started.get("model", args.model),
        "effort": started.get("reasoningEffort"), "ready": True, "sandbox": sandbox,
        "app_url": codex_app.app_url(thread_id),
    }))
    return 0


def _herdr(deadline: float, *args: str, allow_not_ready: bool = False) -> dict:
    remaining = deadline - _monotonic()
    if remaining <= 0:
        raise TimeoutError
    proc = subprocess.run(
        ["herdr", *args], capture_output=True, text=True, timeout=remaining,
    )
    reading_screen = args[:2] in {("agent", "read"), ("pane", "read")}
    try:
        payload = json.loads(proc.stdout or proc.stderr)
    except ValueError as exc:
        if not reading_screen or proc.returncode:
            raise RuntimeError(proc.stderr.strip() or proc.stdout.strip() or "herdr returned no JSON") from exc
        payload = {}
    error = payload.get("error") if isinstance(payload, dict) else None
    if allow_not_ready and error and error.get("code") == "agent_not_ready":
        return {}
    if proc.returncode or error:
        error_type = _PaneBusyError if error and error.get("code") == "agent_pane_busy" else RuntimeError
        raise error_type(f"herdr {' '.join(args[:2])}: {error or proc.stderr.strip()}")
    if reading_screen:
        return {"read": {"text": proc.stdout}}
    return payload["result"]


def _start(args: argparse.Namespace, extra: list[str]) -> int:
    deadline = _monotonic() + args.timeout
    screen = ""
    pane_id = None
    ready = False
    try:
        layout_from = args.split_from or os.environ["HERDR_PANE_ID"]
        layout = _herdr(deadline, "pane", "layout", "--pane", layout_from)["layout"]
        if args.split_from:
            pane = next((pane for pane in layout["panes"] if pane["pane_id"] == args.split_from), None)
        else:
            pane = max(layout["panes"], key=lambda pane: pane["rect"]["width"] * pane["rect"]["height"], default=None)
        if pane is None:
            raise RuntimeError(f"pane {layout_from} is missing from the layout")
        width, height = pane["rect"]["width"], pane["rect"]["height"]
        right_fits, down_fits = width >= 120, height >= 24
        if right_fits and (width >= 2 * height or not down_fits):
            direction = "right"
        elif down_fits:
            direction = "down"
        else:
            print("start_worker: pane too small; close a pane or pass --split-from a larger one", file=sys.stderr)
            return 2
        codex_root = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser()
        env = ["--env", "IMO_CONTEXT_MODE=worker"]
        api_key = _provider_api_key(codex_root)
        if api_key:
            env.extend(["--env", f"CODEX_API_KEY={api_key}"])
        split = _herdr(
            deadline, "pane", "split", "--pane", pane["pane_id"], "--direction", direction,
            "--cwd", args.cwd, "--no-focus", *env,
        )
        pane_id = split["pane"]["pane_id"]
        codex_args = []
        if (codex_root / "imo-worker.config.toml").is_file():
            codex_args.extend(["--profile", "imo-worker"])
        codex_args.extend(["-m", args.model])
        if args.effort:
            codex_args.extend(["-c", f"model_reasoning_effort={args.effort}"])
        overrides, sandbox_mode, sandbox = _sandbox(codex_root, args.read_only)
        for key, value in overrides.items():
            codex_args.extend(["-c", f"{key}={json.dumps(value, ensure_ascii=False)}"])
        if sandbox_mode:
            codex_args.extend(["-s", sandbox_mode])
        codex_args.extend(["-a", "never"])
        retry_deadline = min(deadline, _monotonic() + 10)
        start_deadline = deadline
        while True:
            try:
                _herdr(
                    start_deadline, "agent", "start", args.name, "--kind", "codex", "--pane", pane_id,
                    "--", *codex_args, *extra, allow_not_ready=True,
                )
                break
            except _PaneBusyError:
                remaining = retry_deadline - _monotonic()
                if remaining <= 0:
                    raise
                _sleep(min(1, remaining))
                if _monotonic() >= retry_deadline:
                    raise
                start_deadline = retry_deadline
        model_line = re.compile(r"^\s*" + re.escape(args.model) + r"(?=\s|$)(?:\s+(\w+))?", re.I)
        escape_count = 0
        last_escape = -math.inf
        first_model_at = None
        while _monotonic() < deadline:
            # recent-unwrapped can fail with agent_not_idle on a startup prompt.
            screen = _herdr(
                deadline, "agent", "read", args.name, "--source", "visible", "--lines", "40",
            )["read"]["text"]
            agent = _herdr(deadline, "agent", "get", args.name)["agent"]
            status = agent["agent_status"].lower()
            for line in screen.splitlines():
                match = model_line.match(line)
                if match and first_model_at is None:
                    first_model_at = _monotonic()
                if match and status in {"idle", "done"} and not agent.get("launch_pending", False):
                    effort = match.group(1)
                    if (effort or "").lower() == "default":
                        if _monotonic() - first_model_at < 5:
                            continue
                    elif args.effort and (effort or "").lower() != args.effort.lower():
                        continue
                    print(json.dumps({
                        "name": args.name, "pane_id": pane_id, "model": args.model,
                        "effort": effort, "ready": True, "status_line": line.strip(),
                        "sandbox": sandbox,
                    }))
                    ready = True
                    return 0
            lowered = screen.lower()
            startup_prompt = "update" in lowered or ("hooks" in lowered and ("review" in lowered or "trust" in lowered))
            if status == "blocked" and startup_prompt and escape_count < 5 and _monotonic() - last_escape >= 2:
                _herdr(deadline, "agent", "send-keys", args.name, "esc")
                escape_count += 1
                last_escape = _monotonic()
            _sleep(min(0.5, max(0, deadline - _monotonic())))
    except (TimeoutError, subprocess.TimeoutExpired):
        pass
    finally:
        if pane_id is not None and not ready:
            if not screen:
                # Codex may have exited at launch (auth, flags); keep its message before closing the pane.
                try:
                    tail = _herdr(_monotonic() + 5, "pane", "read", pane_id)["read"]["text"]
                    print("\n".join(tail.rstrip().splitlines()[-15:]), file=sys.stderr)
                except (OSError, RuntimeError, KeyError, TimeoutError, subprocess.TimeoutExpired):
                    pass
            try:
                # Cleanup still needs a bounded chance after the startup deadline expires.
                _herdr(_monotonic() + 5, "pane", "close", pane_id)
            except (OSError, RuntimeError, KeyError, TimeoutError, subprocess.TimeoutExpired) as exc:
                print(f"start_worker: could not close pane {pane_id}: {exc}", file=sys.stderr)
    print(f"start_worker: timed out waiting for {args.name}", file=sys.stderr)
    print("\n".join(screen.splitlines()[-15:]))
    return 1


def _self_test() -> int:
    from contextlib import redirect_stderr, redirect_stdout
    from io import StringIO
    import tempfile
    from unittest.mock import patch

    # The fake executable keeps the self-test away from live Herdr state.
    with tempfile.TemporaryDirectory() as raw:
        fixture = Path(raw).resolve()
        fake = fixture / "herdr"
        fake.write_text(f"#!{sys.executable}\n" + '''import json, sys
from pathlib import Path
root = Path(__file__).parent
calls = root / "calls.jsonl"
previous = [json.loads(line) for line in calls.read_text().splitlines()] if calls.exists() else []
args = sys.argv[1:]
with calls.open("a") as stream:
    stream.write(json.dumps(args) + "\\n")
scenario = json.loads((root / "scenario.json").read_text())
command = args[:2]
if command == ["pane", "layout"]:
    panes = scenario["panes"] or [{"pane_id": args[-1], "rect": {"width": scenario["width"], "height": scenario["height"]}}]
    result = {"layout": {"panes": panes}}
elif command == ["pane", "split"]:
    result = {"pane": {"pane_id": "worker-pane"}}
elif command == ["pane", "close"]:
    result = {}
elif command == ["pane", "read"]:
    print(scenario.get("pane_text", ""), end="")
    sys.exit(0)
elif command == ["agent", "start"]:
    count = sum(call[:2] == command for call in previous)
    errors = scenario["start_errors"]
    print(json.dumps({"error": {"code": errors[min(count, len(errors) - 1)], "message": "startup blocked"}}))
    sys.exit(1)
elif command == ["agent", "read"]:
    count = sum(call[:2] == command for call in previous)
    screens = scenario["screens"]
    screen = screens[min(count, len(screens) - 1)]
    if isinstance(screen, dict):
        print(json.dumps(screen))
        sys.exit(1)
    print(screen, end="")
    sys.exit(0)
elif command == ["agent", "get"]:
    count = sum(call[:2] == ["agent", "read"] for call in previous)
    statuses = scenario["statuses"]
    result = {"agent": {"agent_status": statuses[min(count - 1, len(statuses) - 1)]}}
elif command == ["agent", "send-keys"]:
    result = {}
else:
    raise AssertionError(args)
print(json.dumps({"result": result}))
''', encoding="utf-8")
        fake.chmod(0o755)
        profile = fixture / ".codex/imo-worker.config.toml"
        profile.parent.mkdir()
        profile.write_text("# fixture\n", encoding="utf-8")
        calls_path = fixture / "calls.jsonl"
        ready_line = "  GPT-6-Astra xhigh · ~/Documents/cc-codex-framework"
        ready_screen = "✨ Update available! 0.163.0 -> 0.166.0\n>_ OpenAI Codex\n" + ready_line
        default_line = ready_line.replace("xhigh", "default")
        update_prompt = (
            "Update available · 0.163.0 → 0.166.0\n"
            "› 1. Update now (runs `brew upgrade --cask codex`)\n"
            "  2. Skip\n"
            "  3. Skip until next version\n"
            "  enter continue · esc skip"
        )

        def run(
            argv: list[str], width: int, screens: list[str | dict], statuses: list[str],
            *, height: int = 24, panes: list[dict] | None = None,
            start_errors: list[str] | None = None, start_times: list[float] | None = None,
            pane_text: str = "",
        ) -> tuple:
            calls_path.write_text("", encoding="utf-8")
            (fixture / "scenario.json").write_text(json.dumps({
                "width": width, "height": height, "panes": panes, "screens": screens, "statuses": statuses,
                "start_errors": start_errors or ["agent_not_ready"], "pane_text": pane_text,
            }), encoding="utf-8")
            output, errors = StringIO(), StringIO()
            clock = [0.0]
            escape_times = []
            real_herdr = _herdr

            def sleep(seconds: float) -> None:
                clock[0] += seconds

            def timed_herdr(deadline: float, *args: str, **kwargs) -> dict:
                if args[:2] == ("agent", "send-keys"):
                    escape_times.append(clock[0])
                if args[:2] == ("agent", "start") and start_times is not None:
                    start_times.append(clock[0])
                return real_herdr(deadline, *args, **kwargs)

            with patch(__name__ + "._monotonic", side_effect=lambda: clock[0]), \
                    patch(__name__ + "._sleep", side_effect=sleep), \
                    patch(__name__ + "._herdr", side_effect=timed_herdr), \
                    redirect_stdout(output), redirect_stderr(errors):
                code = main(argv)
            calls = [json.loads(line) for line in calls_path.read_text().splitlines()]
            return code, output.getvalue(), errors.getvalue(), calls, escape_times, clock[0]

        with patch.dict(os.environ, {
            "PATH": str(fixture) + os.pathsep + os.environ.get("PATH", ""),
            "HERDR_ENV": "1", "HERDR_PANE_ID": "parent-pane",
        }), patch.object(Path, "home", return_value=fixture):
            os.environ.pop("CODEX_HOME", None)
            code, output, errors, calls, _, _ = run(
                ["test-worker", "--cwd", str(fixture), "--effort", "xhigh"], 158,
                ["Hooks require REVIEW before you TRUST them.\n" + ready_line, ready_screen],
                ["blocked", "done"],
                panes=[
                    {"pane_id": "parent-pane", "rect": {"width": 79, "height": 12}},
                    {"pane_id": "wide-pane", "rect": {"width": 200, "height": 12}},
                    {"pane_id": "largest-pane", "rect": {"width": 158, "height": 36}},
                ],
            )
            assert code == 0, errors
            assert json.loads(output) == {
                "name": "test-worker", "pane_id": "worker-pane", "model": "gpt-6-astra",
                "effort": "xhigh", "ready": True, "status_line": ready_line.strip(),
                "sandbox": "workspace-write",
            }
            assert calls == [
                ["pane", "layout", "--pane", "parent-pane"],
                ["pane", "split", "--pane", "largest-pane", "--direction", "right", "--cwd", str(fixture),
                 "--no-focus", "--env", "IMO_CONTEXT_MODE=worker"],
                ["agent", "start", "test-worker", "--kind", "codex", "--pane", "worker-pane", "--",
                 "--profile", "imo-worker", "-m", "gpt-6-astra", "-c", "model_reasoning_effort=xhigh",
                 "-s", "workspace-write", "-a", "never"],
                ["agent", "read", "test-worker", "--source", "visible", "--lines", "40"],
                ["agent", "get", "test-worker"],
                ["agent", "send-keys", "test-worker", "esc"],
                ["agent", "read", "test-worker", "--source", "visible", "--lines", "40"],
                ["agent", "get", "test-worker"],
            ], calls

            start_times = []
            code, output, errors, calls, _, elapsed = run(
                ["busy", "--effort", "xhigh", "--", "--add-dir", str(fixture)], 158, [ready_line], ["idle"],
                start_errors=["agent_pane_busy"] * 3 + ["agent_not_ready"], start_times=start_times,
            )
            assert code == 0 and json.loads(output)["ready"], errors
            assert start_times == [0, 1, 2, 3] and elapsed == 3
            assert calls[2:6] == [[
                "agent", "start", "busy", "--kind", "codex", "--pane", "worker-pane", "--",
                "--profile", "imo-worker", "-m", "gpt-6-astra", "-c", "model_reasoning_effort=xhigh",
                "-s", "workspace-write", "-a", "never", "--add-dir", str(fixture),
            ]] * 4, calls
            assert not any(call[:2] == ["pane", "close"] for call in calls)
            assert sum(call[:2] == ["pane", "split"] for call in calls) == 1

            for timeout, error, expected_times, expected_elapsed in (
                (90, "agent_pane_busy", list(range(10)), 10),
                (2.5, "agent_pane_busy", [0, 1, 2], 2.5),
                (90, "agent_name_taken", [0], 0),
            ):
                start_times = []
                code, output, errors, calls, _, elapsed = run(
                    ["failed-start", "--timeout", str(timeout)], 158, [], [],
                    start_errors=[error], start_times=start_times,
                )
                assert code == 1 and error in errors and not output, errors
                assert start_times == expected_times and elapsed == expected_elapsed, (start_times, elapsed)
                assert calls[2:-2] == [calls[2]] * len(expected_times), calls
                assert calls[-2:] == [["pane", "read", "worker-pane"], ["pane", "close", "worker-pane"]], calls
                assert sum(call[:2] == ["pane", "split"] for call in calls) == 1

            code, output, errors, calls, _, _ = run(
                ["exited", "--timeout", "1"], 158, [], [], start_errors=["timeout"],
                pane_text="% codex -m deepseek-flash\nAPI key auth is missing a key.\n% ",
            )
            assert code == 1 and "API key auth is missing a key." in errors and not output, errors
            assert calls[-2:] == [["pane", "read", "worker-pane"], ["pane", "close", "worker-pane"]], calls

            custom_codex_root = fixture / "custom-codex"
            custom_codex_root.mkdir()
            with patch.dict(os.environ, CODEX_HOME=str(custom_codex_root)):
                code, output, errors, calls, _, _ = run(
                    ["custom-missing"], 158, [ready_line], ["idle"],
                )
                assert code == 0 and json.loads(output)["ready"], errors
                assert "--profile" not in calls[2]  # Ignore the profile under ~/.codex.
                (custom_codex_root / "imo-worker.config.toml").write_text("# fixture\n", encoding="utf-8")
                code, output, errors, calls, _, _ = run(
                    ["custom-profile"], 158, [ready_line], ["idle"],
                )
                assert code == 0 and json.loads(output)["ready"], errors
                profile_index = calls[2].index("--profile")
                assert calls[2][profile_index + 1] == "imo-worker"

                # API-key login without a stored key borrows the active provider's bearer token.
                config = custom_codex_root / "config.toml"
                auth = custom_codex_root / "auth.json"
                config.write_text(
                    'model_provider = "deepseek"\n[model_providers.other]\nexperimental_bearer_token = "sk-other"\n'
                    '[model_providers.deepseek]\nexperimental_bearer_token = "sk-deep"\n', encoding="utf-8",
                )
                for auth_contents, environ, expected in (
                    ('{"auth_mode": "apikey"}', {}, ["--env", "CODEX_API_KEY=sk-deep"]),
                    ('{"auth_mode": "apikey", "OPENAI_API_KEY": "sk-stored"}', {}, []),
                    ('{"auth_mode": "chatgpt"}', {}, []),
                    ('{"auth_mode": "apikey"}', {"CODEX_API_KEY": "sk-env"}, []),
                ):
                    auth.write_text(auth_contents, encoding="utf-8")
                    with patch.dict(os.environ, environ):
                        code, output, errors, calls, _, _ = run(["keyed"], 158, [ready_line], ["idle"])
                    assert code == 0, errors
                    assert calls[1][-2 - len(expected):] == ["--env", "IMO_CONTEXT_MODE=worker", *expected], calls[1]
                auth.unlink()

                config = custom_codex_root / "config.toml"
                for contents, read_only, expected_args, sandbox in (
                    ("", False, ["-s", "workspace-write"], "workspace-write"),
                    ("", True, ["-s", "read-only"], "read-only"),
                    ('# default_permissions = "ignored"\n [profiles.other] # table\n'
                     'default_permissions = "nested"\n', False, ["-s", "workspace-write"], "workspace-write"),
                    ('default_permissions = "guarded"\n[permissions.guarded]\nextends = ":workspace"\n',
                     False, [], "profile:guarded"),
                    ('  default_permissions = "guarded" # inherited\n[permissions.guarded]\n',
                     True, ["-c", 'permissions.guarded.extends=":read-only"'], "profile:guarded:read-only"),
                    ('default_permissions = ":workspace"\n', False, [], "profile::workspace"),
                    ('default_permissions = ":workspace"\n', True,
                     ["-c", 'default_permissions=":read-only"'], "read-only"),
                    ('default_permissions = "team.guarded"\n', True,
                     ["-c", 'permissions."team.guarded".extends=":read-only"'], "profile:team.guarded:read-only"),
                    ('default_permissions = "team \\"guarded\\""\n', True,
                     ["-c", 'permissions."team \\"guarded\\"".extends=":read-only"'], 'profile:team "guarded":read-only'),
                ):
                    config.write_text(contents, encoding="utf-8")
                    code, output, errors, calls, _, _ = run(
                        ["permissions", *(["--read-only"] if read_only else [])], 158, [ready_line], ["idle"],
                    )
                    assert code == 0 and json.loads(output)["sandbox"] == sandbox, (contents, errors, output)
                    assert calls[2] == [
                        "agent", "start", "permissions", "--kind", "codex", "--pane", "worker-pane", "--",
                        "--profile", "imo-worker", "-m", "gpt-6-astra", *expected_args, "-a", "never",
                    ], calls[2]

            profile.unlink()
            extra = ["-c", 'sandbox_workspace_write.writable_roots=["/example"]']
            code, output, errors, calls, escape_times, _ = run(
                ["scan", "--read-only", "--split-from", "chosen-pane", "--", *extra], 139,
                [ready_screen, "Hooks to review", ready_screen, ready_screen],
                ["blocked", "blocked", "starting", "idle"],
                panes=[
                    {"pane_id": "chosen-pane", "rect": {"width": 139, "height": 80}},
                    {"pane_id": "larger-pane", "rect": {"width": 200, "height": 80}},
                ],
            )
            assert code == 0 and json.loads(output)["ready"], errors
            assert json.loads(output)["sandbox"] == "read-only"
            assert calls[0] == ["pane", "layout", "--pane", "chosen-pane"]
            assert calls[1] == [
                "pane", "split", "--pane", "chosen-pane", "--direction", "down", "--cwd", str(Path.cwd()),
                "--no-focus", "--env", "IMO_CONTEXT_MODE=worker",
            ]
            assert calls[2] == [
                "agent", "start", "scan", "--kind", "codex", "--pane", "worker-pane", "--",
                "-m", "gpt-6-astra", "-s", "read-only", "-a", "never", *extra,
            ]
            assert sum(call[:2] == ["agent", "start"] for call in calls) == 1
            assert [call for call in calls if call[:2] == ["agent", "send-keys"]] == [
                ["agent", "send-keys", "scan", "esc"],
            ]
            assert escape_times == [0.0]

            for width, height, direction in (
                (120, 24, "right"), (120, 61, "down"),
                (120, 23, "right"), (119, 24, "down"),
                (119, 23, None), (79, 12, None),
            ):
                code, output, errors, calls, _, _ = run(
                    ["size-check"], width, [ready_line], ["idle"], height=height,
                )
                if direction is None:
                    assert code == 2 and not output
                    assert "pane too small; close a pane or pass --split-from a larger one" in errors
                    assert calls == [["pane", "layout", "--pane", "parent-pane"]]
                else:
                    assert code == 0 and json.loads(output)["ready"], errors
                    assert calls[1][:2] == ["pane", "split"]
                    assert calls[1][calls[1].index("--direction") + 1] == direction

            code, output, errors, _, escape_times, elapsed = run(
                ["working"], 158, [ready_line], ["working", "idle"],
            )
            assert code == 0 and json.loads(output)["ready"], errors
            assert elapsed == 0.5 and not escape_times

            code, _, errors, calls, escape_times, _ = run(
                ["starting", "--timeout", "3"], 158, [ready_screen], ["starting"],
            )
            assert code == 1 and "timed out" in errors
            assert calls[-1] == ["pane", "close", "worker-pane"]
            assert not escape_times
            assert not any(call[:2] == ["agent", "send-keys"] for call in calls)

            code, _, errors, calls, escape_times, _ = run(
                ["blocked", "--timeout", "12"], 158, [ready_screen], ["blocked"],
            )
            assert code == 1 and "timed out" in errors
            assert sum(call[:2] == ["agent", "send-keys"] for call in calls) == 5
            assert len(escape_times) == 5 and escape_times[0] == 0
            assert all(later - earlier >= 2 for earlier, later in zip(escape_times, escape_times[1:]))

            code, output, errors, calls, escape_times, _ = run(
                ["update"], 158, [update_prompt, ready_screen], ["blocked", "idle"],
            )
            assert code == 0 and json.loads(output)["ready"], errors
            assert escape_times == [0.0]
            assert [call for call in calls if call[:2] == ["agent", "send-keys"]] == [
                ["agent", "send-keys", "update", "esc"],
            ]

            code, _, errors, calls, escape_times, _ = run(
                ["read-error"], 158,
                [{"error": {"code": "agent_not_idle", "message": "fixture read error"}}], [],
            )
            assert code == 1 and "agent_not_idle" in errors
            assert calls[-3][:2] == ["agent", "read"] and not escape_times
            assert calls[-2:] == [["pane", "read", "worker-pane"], ["pane", "close", "worker-pane"]]

            for effort_args in ([], ["--effort", "xhigh"]):
                code, output, errors, _, escape_times, elapsed = run(
                    ["effort", *effort_args], 158,
                    ["Starting Codex", default_line, ready_line], ["starting", "idle", "idle"],
                )
                assert code == 0 and json.loads(output)["effort"] == "xhigh", errors
                assert elapsed == 1.0 and not escape_times

                code, output, errors, _, escape_times, elapsed = run(
                    ["default", *effort_args], 158,
                    ["Starting Codex", default_line], ["starting", "idle"],
                )
                assert code == 0 and json.loads(output)["effort"] == "default", errors
                assert json.loads(output)["status_line"] == default_line.strip()
                assert elapsed == 5.5 and not escape_times  # Five seconds after the first model line.

            stalled = "\n".join(f"waiting {index}" for index in range(20))
            code, output, errors, _, _, _ = run(
                ["stalled", "--timeout", "1"], 140, [stalled], ["starting"],
            )
            assert code == 1 and "timed out" in errors
            assert output.splitlines() == stalled.splitlines()[-15:]

            # --app needs no Herdr: it hands the same model, effort and sandbox to a Codex App thread.
            import codex_app
            started = {"thread": {"id": "thread-1"}, "model": "gpt-6-astra", "reasoningEffort": "xhigh"}
            calls_path.write_text("", encoding="utf-8")
            os.environ.pop("HERDR_ENV")
            with patch.object(codex_app, "start_thread", return_value=started) as fake, redirect_stderr(StringIO()):
                assert main(["app", "--app", "--", "-c", "x=1"]) == 2
            assert fake.call_count == 0
            with patch.object(codex_app, "start_thread", return_value=started) as fake, \
                    redirect_stdout(StringIO()) as output:
                assert main(["app", "--app", "--read-only", "--effort", "xhigh", "--cwd", str(fixture),
                             "--", "--add-dir", str(fixture)]) == 0
            assert fake.call_args.kwargs == {
                "name": "app", "cwd": str(fixture), "model": "gpt-6-astra", "sandbox": "read-only",
                "config": {"model_reasoning_effort": "xhigh", "sandbox_workspace_write.writable_roots": [str(fixture)]},
                "deadline": fake.call_args.kwargs["deadline"],
            }, fake.call_args
            assert json.loads(output.getvalue()) == {
                "name": "app", "thread_id": "thread-1", "model": "gpt-6-astra", "effort": "xhigh", "ready": True,
                "sandbox": "read-only", "app_url": "codex://threads/thread-1",
            }
            assert calls_path.read_text(encoding="utf-8") == ""
    print("start_worker self-test: ok")
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    extra = []
    if "--" in argv:
        separator = argv.index("--")
        argv, extra = argv[:separator], argv[separator + 1:]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", nargs="?")
    parser.add_argument("--cwd", default=str(Path.cwd()))
    parser.add_argument("--model", default="gpt-6-astra")
    parser.add_argument("--effort")
    parser.add_argument("--read-only", action="store_true")
    parser.add_argument("--split-from")
    parser.add_argument("--app", action="store_true", help="start a Codex App thread instead of a Herdr pane")
    parser.add_argument("--timeout", type=float, default=90)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)
    if args.self_test:
        return _self_test()
    if not args.name:
        parser.error("name is required")
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("--timeout must be a positive number")
    args.cwd = str(Path(args.cwd).expanduser().resolve())
    if not Path(args.cwd).is_dir():
        parser.error("--cwd must be an existing directory")
    if args.app:
        try:
            return _start_app(args, extra)
        except (OSError, RuntimeError, KeyError, TimeoutError, subprocess.TimeoutExpired) as exc:
            print(f"start_worker: {exc}", file=sys.stderr)
            return 1
    if os.environ.get("HERDR_ENV") != "1":
        parser.error("run inside Herdr (HERDR_ENV=1)")
    if not (args.split_from or os.environ.get("HERDR_PANE_ID")):
        parser.error("--split-from or HERDR_PANE_ID is required")
    try:
        return _start(args, extra)
    except (OSError, RuntimeError, KeyError) as exc:
        print(f"start_worker: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
