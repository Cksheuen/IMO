#!/usr/bin/env python3
"""Run delegated Codex workers as Codex App threads on the shared local app-server daemon."""

from __future__ import annotations

import argparse
import base64
from collections import deque
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import re
import socket
import struct
import subprocess
import sys
import time

# Recorded as the thread's originator; codex_context.py gives such sessions the lean worker context.
ORIGINATOR = "imo-delegate"
WORKERS_FILE = "imo-app-workers.json"


def app_url(thread_id: str) -> str:
    return f"codex://threads/{thread_id}"


def worker_config(codex_root: Path) -> dict:
    """The imo-worker profile as thread config overrides; app-server takes no --profile."""
    try:
        lines = (codex_root / "imo-worker.config.toml").read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return {}
    config, table = {}, ""
    for line in lines:
        line = line.split("#", 1)[0].strip()
        header = re.fullmatch(r"\[([^\[\]]+)\]", line)
        if header:
            table = header.group(1).strip()
            continue
        match = re.fullmatch(r"([A-Za-z0-9_-]+)\s*=\s*(.+)", line)
        # Per-project trust entries are the CLI's business, not worker settings.
        if match and not table.startswith("projects"):
            config[f"{table}.{match.group(1)}" if table else match.group(1)] = json.loads(match.group(2))
    return config


class Client:
    """JSON-RPC over the daemon's WebSocket control socket, as the Codex App connects to it."""

    def __init__(self, sock_path: Path, deadline: float):
        self.deadline = deadline
        self.sock = socket.socket(socket.AF_UNIX)
        self._timeout()
        self.sock.connect(str(sock_path))
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((
            "GET /rpc HTTP/1.1\r\nHost: localhost\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
        ).encode())
        self.buffer = b""
        while b"\r\n\r\n" not in self.buffer:
            self.buffer += self._recv()
        head, self.buffer = self.buffer.split(b"\r\n\r\n", 1)
        if b" 101 " not in head.split(b"\r\n", 1)[0]:
            raise RuntimeError(f"app-server refused the WebSocket upgrade: {head[:200]!r}")
        self.next_id = 0
        self.notifications: deque = deque()
        self.call("initialize", {"clientInfo": {"name": ORIGINATOR, "version": "1"}})
        self.send({"method": "initialized"})

    def _timeout(self) -> None:
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError
        self.sock.settimeout(remaining)

    def _recv(self) -> bytes:
        self._timeout()
        chunk = self.sock.recv(65536)
        if not chunk:
            raise RuntimeError("app-server closed the connection")
        return chunk

    def _take(self, size: int) -> bytes:
        while len(self.buffer) < size:
            self.buffer += self._recv()
        data, self.buffer = self.buffer[:size], self.buffer[size:]
        return data

    def send(self, message: dict) -> None:
        data = json.dumps(message).encode()
        size = len(data)
        if size < 126:
            header = struct.pack(">BB", 0x81, 0x80 | size)
        elif size < 1 << 16:
            header = struct.pack(">BBH", 0x81, 0x80 | 126, size)
        else:
            header = struct.pack(">BBQ", 0x81, 0x80 | 127, size)
        mask = os.urandom(4)
        self._timeout()
        self.sock.sendall(header + mask + bytes(byte ^ mask[index % 4] for index, byte in enumerate(data)))

    def receive(self) -> dict:
        message = b""
        while True:
            first, second = self._take(2)
            opcode, size = first & 0x0F, second & 0x7F
            if size == 126:
                size = struct.unpack(">H", self._take(2))[0]
            elif size == 127:
                size = struct.unpack(">Q", self._take(8))[0]
            payload = self._take(size)
            if opcode == 0x8:
                raise RuntimeError("app-server closed the connection")
            if opcode in (0x9, 0xA):
                continue
            message += payload
            if first & 0x80:
                return json.loads(message)

    def call(self, method: str, params: dict) -> dict:
        self.next_id += 1
        request_id = self.next_id
        self.send({"id": request_id, "method": method, "params": params})
        while True:
            message = self.receive()
            if message.get("id") == request_id and "method" not in message:
                if "error" in message:
                    raise RuntimeError(f"{method}: {message['error'].get('message', message['error'])}")
                return message["result"]
            self.notifications.append(message)

    def next_message(self) -> dict:
        return self.notifications.popleft() if self.notifications else self.receive()

    def close(self) -> None:
        self.sock.close()


def connect(codex_root: Path, deadline: float) -> Client:
    sock_path = codex_root / "app-server-control/app-server-control.sock"
    try:
        return Client(sock_path, deadline)
    except (FileNotFoundError, ConnectionRefusedError):
        pass
    proc = subprocess.run(
        ["codex", "app-server", "daemon", "start"], capture_output=True, text=True,
        timeout=max(1, deadline - time.monotonic()),
    )
    if proc.returncode:
        raise RuntimeError(f"codex app-server daemon start: {proc.stderr.strip()[-500:] or proc.stdout.strip()[-500:]}")
    return Client(sock_path, deadline)


@contextmanager
def _workers(codex_root: Path):
    """The settings each worker started with, keyed by thread id, under a lock for parallel starts."""
    path = codex_root / WORKERS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path.with_suffix(".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            workers = json.loads(path.read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError):
            workers = {}
        before = json.dumps(workers, sort_keys=True)
        yield workers
        if json.dumps(workers, sort_keys=True) != before:
            temporary = path.with_suffix(".tmp")
            temporary.write_text(json.dumps(workers, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
            temporary.replace(path)


def _thread_id(workers: dict, target: str) -> str | None:
    if target in workers:
        return target
    named = [(worker.get("started", 0), thread_id) for thread_id, worker in workers.items() if worker.get("name") == target]
    return max(named)[1] if named else None


def start_thread(codex_root: Path, *, name: str, cwd: str, model: str, sandbox: str | None,
                 config: dict, deadline: float) -> dict:
    client = connect(codex_root, deadline)
    try:
        with _workers(codex_root) as workers:
            if _thread_id(workers, name) in client.call("thread/loaded/list", {}).get("data", []):
                raise RuntimeError(f"a worker thread named {name!r} is still loaded; pick another name")
            params = {"cwd": cwd, "model": model, "approvalPolicy": "never", "config": config or None}
            if sandbox:
                params["sandbox"] = sandbox
            started = client.call("thread/start", params)
            thread_id = started["thread"]["id"]
            client.call("thread/name/set", {"threadId": thread_id, "name": name})
            workers[thread_id] = {"name": name, "params": params, "started": time.time()}
        return started
    finally:
        client.close()


def _final_text(turn: dict, seen: list[str]) -> str:
    texts = [item.get("text", "") for item in turn.get("items") or [] if item.get("type") == "agentMessage"]
    return (texts or seen or [""])[-1]


def prompt(codex_root: Path, target: str, text: str, deadline: float) -> dict:
    client = connect(codex_root, deadline)
    try:
        with _workers(codex_root) as workers:
            thread_id = _thread_id(workers, target)
            if not thread_id:
                raise RuntimeError(f"no worker thread {target!r}; start one with start_worker.py --app")
            params = workers[thread_id]["params"]
        # Resume subscribes this connection; without the start settings it falls back to config defaults.
        client.call("thread/resume", {
            "threadId": thread_id, "excludeTurns": True,
            **{key: params[key] for key in ("model", "approvalPolicy", "sandbox", "config") if key in params},
        })
        turn_id = client.call("turn/start", {
            "threadId": thread_id, "input": [{"type": "text", "text": text}],
        })["turn"]["id"]
        seen = []
        while True:
            try:
                message = client.next_message()
            except (TimeoutError, socket.timeout):
                return {"thread_id": thread_id, "turn_id": turn_id, "status": "running", "app_url": app_url(thread_id)}
            method, params = message.get("method"), message.get("params") or {}
            if "id" in message and method:
                # An approval or question the worker cannot settle alone; it waits in the thread.
                return {"thread_id": thread_id, "turn_id": turn_id, "status": "waiting", "request": method,
                        "params": params, "app_url": app_url(thread_id)}
            if params.get("threadId") != thread_id:
                continue
            if method == "item/completed" and (params.get("item") or {}).get("type") == "agentMessage":
                seen.append(params["item"].get("text", ""))
            elif method == "turn/completed" and params["turn"].get("id") == turn_id:
                turn = params["turn"]
                result = {"thread_id": thread_id, "turn_id": turn_id, "status": turn.get("status"),
                          "final_message": _final_text(turn, seen), "app_url": app_url(thread_id)}
                if turn.get("error"):
                    result["error"] = turn["error"]
                return result
    finally:
        client.close()


def _self_test() -> int:
    from contextlib import redirect_stdout
    from io import StringIO
    import tempfile
    import threading
    from unittest.mock import patch

    thread_id = "01a1edfe-36f5-7e70-a28a-8ccf18e5f30b"
    calls: list[dict] = []
    script: dict = {}

    def serve(server: socket.socket) -> None:
        while True:
            try:
                conn, _ = server.accept()
            except OSError:
                return
            with conn:
                data = b""
                while b"\r\n\r\n" not in data:
                    data += conn.recv(4096)
                data = data.split(b"\r\n\r\n", 1)[1]
                conn.sendall(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\n")

                def frame(message: dict) -> None:
                    body = json.dumps(message).encode()
                    size = len(body)
                    header = struct.pack(">BB", 0x81, size) if size < 126 else struct.pack(">BBH", 0x81, 126, size)
                    conn.sendall(header + body)

                while True:
                    while len(data) < 2:
                        chunk = conn.recv(65536)
                        if not chunk:
                            break
                        data += chunk
                    if len(data) < 2:
                        break
                    size, offset = data[1] & 0x7F, 2
                    if size == 126:
                        size, offset = struct.unpack(">H", data[2:4])[0], 4
                    while len(data) < offset + 4 + size:
                        data += conn.recv(65536)
                    mask = data[offset:offset + 4]
                    body = bytes(b ^ mask[i % 4] for i, b in enumerate(data[offset + 4:offset + 4 + size]))
                    data = data[offset + 4 + size:]
                    message = json.loads(body)
                    calls.append(message)
                    method = message.get("method")
                    if "id" not in message:
                        continue
                    if method == "thread/loaded/list":
                        result = {"data": script.get("loaded", [])}
                    elif method in ("thread/start", "thread/resume"):
                        result = {"thread": {"id": thread_id}, "model": "gpt-6-astra", "reasoningEffort": "xhigh"}
                    elif method == "turn/start":
                        frame({"id": message["id"], "result": {"turn": {"id": "turn-1"}}})
                        for event in script.get("events", []):
                            frame(event)
                        continue
                    else:
                        result = {}
                    frame({"id": message["id"], "result": result})

    with tempfile.TemporaryDirectory(dir="/tmp") as raw:
        root = Path(raw)
        (root / "app-server-control").mkdir()
        server = socket.socket(socket.AF_UNIX)
        server.bind(str(root / "app-server-control/app-server-control.sock"))
        server.listen()
        threading.Thread(target=serve, args=(server,), daemon=True).start()
        (root / "imo-worker.config.toml").write_text(
            "# fixture\n[features]\nmemories = false\n[skills]\nmax_context_tokens = 1\n"
            '[projects."/tmp/x"]\ntrust_level = "trusted"\n', encoding="utf-8",
        )
        assert worker_config(root) == {"features.memories": False, "skills.max_context_tokens": 1}
        deadline = time.monotonic() + 10

        started = start_thread(root, name="w", cwd="/repo", model="gpt-6-astra", sandbox="read-only",
                               config={"features.memories": False}, deadline=deadline)
        assert started["thread"]["id"] == thread_id
        assert [call.get("method") for call in calls] == [
            "initialize", "initialized", "thread/loaded/list", "thread/start", "thread/name/set"]
        assert calls[0]["params"]["clientInfo"]["name"] == ORIGINATOR
        start_params = {"cwd": "/repo", "model": "gpt-6-astra", "approvalPolicy": "never",
                        "config": {"features.memories": False}, "sandbox": "read-only"}
        assert calls[3]["params"] == start_params
        assert calls[4]["params"] == {"threadId": thread_id, "name": "w"}
        workers = json.loads((root / WORKERS_FILE).read_text(encoding="utf-8"))
        assert workers[thread_id]["name"] == "w" and workers[thread_id]["params"] == start_params

        # A name is taken while its thread is loaded; once unloaded the name maps to the newest thread.
        script["loaded"] = [thread_id]
        try:
            start_thread(root, name="w", cwd="/repo", model="m", sandbox=None, config={}, deadline=deadline)
            raise AssertionError("duplicate name accepted")
        except RuntimeError as exc:
            assert "still loaded" in str(exc)
        script["loaded"] = []
        stale = {"name": "w", "params": {"sandbox": "danger-full-access"}, "started": 0}
        (root / WORKERS_FILE).write_text(json.dumps(dict(workers, old=stale)), encoding="utf-8")

        done = {"method": "turn/completed", "params": {"threadId": thread_id, "turn": {
            "id": "turn-1", "status": "completed", "items": [{"type": "agentMessage", "text": "REPORT"}]}}}
        script["events"] = [
            {"method": "turn/completed", "params": {"threadId": "other", "turn": {"id": "turn-1"}}},
            {"method": "item/completed", "params": {"threadId": thread_id, "item": {"type": "agentMessage", "text": "x"}}},
            done,
        ]
        calls.clear()
        result = prompt(root, "w", "[delegated] go", deadline)
        assert result == {"thread_id": thread_id, "turn_id": "turn-1", "status": "completed",
                          "final_message": "REPORT", "app_url": app_url(thread_id)}, result
        resume = next(call for call in calls if call.get("method") == "thread/resume")
        assert resume["params"] == {"threadId": thread_id, "excludeTurns": True, "model": "gpt-6-astra",
                                    "approvalPolicy": "never", "sandbox": "read-only",
                                    "config": {"features.memories": False}}, resume
        assert next(call for call in calls if call.get("method") == "turn/start")["params"]["input"] == [
            {"type": "text", "text": "[delegated] go"}]

        done["params"]["turn"]["items"] = []
        done["params"]["turn"]["status"] = "failed"
        done["params"]["turn"]["error"] = {"message": "boom"}
        result = prompt(root, thread_id, "again", deadline)
        assert (result["status"], result["final_message"], result["error"]) == ("failed", "x", {"message": "boom"})

        script["events"] = [{"id": 7, "method": "item/tool/requestUserInput", "params": {"threadId": thread_id}}]
        assert prompt(root, thread_id, "ask", deadline)["status"] == "waiting"

        script["events"] = []
        assert prompt(root, thread_id, "slow", time.monotonic() + 0.5)["status"] == "running"

        try:
            prompt(root, "missing", "x", deadline)
            raise AssertionError("missing thread accepted")
        except RuntimeError as exc:
            assert "no worker thread" in str(exc)
        assert [call.get("method") for call in calls[-2:]] == ["initialize", "initialized"]

        output = StringIO()
        with patch(__name__ + ".prompt", return_value={"status": "completed"}) as fake, redirect_stdout(output):
            assert main(["prompt", "w", "hello", "--timeout", "5"]) == 0
        assert fake.call_args.args[1:3] == ("w", "hello") and json.loads(output.getvalue())["status"] == "completed"
        with patch(__name__ + ".prompt", return_value={"status": "failed"}), redirect_stdout(StringIO()):
            assert main(["prompt", "w", "hello"]) == 1
        server.close()
    print("codex_app self-test: ok")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    commands = parser.add_subparsers(dest="command")
    send = commands.add_parser("prompt", help="send a prompt to a worker thread and wait for the turn to end")
    send.add_argument("thread", help="worker name or thread id")
    send.add_argument("text")
    send.add_argument("--timeout", type=float, default=2400, help="seconds to wait (default 2400)")
    args = parser.parse_args(argv)
    if args.self_test:
        return _self_test()
    if args.command != "prompt":
        parser.error("a command is required")
    codex_root = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser()
    try:
        result = prompt(codex_root, args.thread, args.text, time.monotonic() + args.timeout)
    except (OSError, RuntimeError, KeyError, TimeoutError, subprocess.TimeoutExpired) as exc:
        print(f"codex_app: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return {"completed": 0, "running": 124, "waiting": 3}.get(result["status"], 1)


if __name__ == "__main__":
    raise SystemExit(main())
