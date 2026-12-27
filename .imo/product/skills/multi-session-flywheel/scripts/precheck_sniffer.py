#!/usr/bin/env python3
"""Deterministic Anti-Cheat & Diff-Health Precheck Sniffer.

Scans repository diffs (or full source trees) and optional paired media reports
for structural anti-patterns BEFORE dispatching a Blind Adversarial Reviewer:
  1. Tautological / post-clamp telemetry or assertions (clamping a variable
     immediately before recording its min/max or asserting its bound).
  2. Silent error swallowing (`except: pass`, empty `catch {}`).
  3. Suspicious gate/test bypasses in added diff lines (test skips, hardcoded
     pass flags).
  4. Consumer preview media degradation (GIF/preview resolution shrinkage or
     FPS drift relative to paired source video), using stdlib GIF parsing +
     optional `ffprobe`.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1

CODE_EXTS = {
    ".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx",
    ".go", ".rs", ".java", ".kt", ".swift", ".gd", ".c", ".cc", ".cpp", ".h",
}
SKIP_DIRS = {
    ".git", ".hg", ".svn", ".godot", ".venv", "venv",
    "node_modules", "__pycache__", "dist", "build", "target", ".next",
}

CLAMP_ASSIGN_RE = re.compile(
    r"\b([A-Za-z_][A-Za-z0-9_]*)(?:\s*:\s*[A-Za-z0-9_.\[\]]+)?\s*[:=]+\s*"
    r"(?:clampf?|minf?|maxf?|min|max|Math\.min|Math\.max|np\.clip|torch\.clamp)\s*\("
)
TELEMETRY_OBS_RE = re.compile(
    r"\b(max_observed_[A-Za-z0-9_]*|min_observed_[A-Za-z0-9_]*|"
    r"observed_max_[A-Za-z0-9_]*|observed_min_[A-Za-z0-9_]*)\s*=\s*"
    r"(?:maxf?|minf?|max|min|Math\.max|Math\.min)\s*\([^,\n]+,\s*"
    r"(?:absf?\s*\(|abs\s*\(|Math\.abs\s*\(|rad_to_deg\s*\()*([A-Za-z_][A-Za-z0-9_]*)"
)
EMPTY_EXCEPT_RE = re.compile(
    r"^\s*except(?:\s+[A-Za-z0-9_., ()]+)?:\s*(?:pass|\.\.\.)\s*(?:#.*)?$"
)
EMPTY_CATCH_RE = re.compile(
    r"\bcatch\s*(?:\([^)]*\))?\s*\{\s*(?://[^\n]*)?\}"
)
TEST_BYPASS_RE = re.compile(
    r"(?:@(?:pytest\.mark\.skip|unittest\.skip)\b|"
    r"\b(?:test|it|describe)\.skip\s*\(|"
    r"\bxit\s*\(|"
    r"\bpassed\s*=\s*True\b|"
    r'"passed"\s*:\s*true\b)'
)


def _is_git_repo(repo: Path) -> bool:
    proc = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "--is-inside-work-tree"],
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.returncode == 0 and proc.stdout.strip() == "true"


def _git_changed_files_and_added_lines(
    repo: Path, base: str | None
) -> tuple[list[Path], dict[Path, set[int]]]:
    """Return changed/untracked code files and 1-based added line numbers."""
    changed: set[Path] = set()
    added_lines: dict[Path, set[int]] = {}

    diff_cmd = ["git", "-C", str(repo), "diff", "--unified=0", "--no-color"]
    if base:
        diff_cmd.append(base)
    proc = subprocess.run(diff_cmd, capture_output=True, text=True, check=False)
    if proc.returncode == 0:
        cur_file: Path | None = None
        cur_line = 0
        for raw in proc.stdout.splitlines():
            if raw.startswith("+++ b/"):
                rel = raw[6:].strip()
                cur_file = (repo / rel).resolve()
                changed.add(cur_file)
                added_lines.setdefault(cur_file, set())
            elif raw.startswith("@@ "):
                m = re.search(r"\+(\d+)", raw)
                cur_line = int(m.group(1)) if m else 0
            elif raw.startswith("+") and not raw.startswith("+++"):
                if cur_file is not None and cur_line > 0:
                    added_lines[cur_file].add(cur_line)
                cur_line += 1

    # Include staged + untracked files when scanning working tree (no --base).
    if not base:
        staged = subprocess.run(
            ["git", "-C", str(repo), "diff", "--cached", "--name-only"],
            capture_output=True,
            text=True,
            check=False,
        )
        if staged.returncode == 0:
            for rel in staged.stdout.splitlines():
                if rel.strip():
                    changed.add((repo / rel.strip()).resolve())
        untracked = subprocess.run(
            ["git", "-C", str(repo), "ls-files", "--others", "--exclude-standard"],
            capture_output=True,
            text=True,
            check=False,
        )
        if untracked.returncode == 0:
            for rel in untracked.stdout.splitlines():
                if rel.strip():
                    changed.add((repo / rel.strip()).resolve())

    existing = sorted(p for p in changed if p.is_file() and p.suffix in CODE_EXTS)
    return existing, added_lines


def _collect_all_code_files(repo: Path) -> list[Path]:
    out: list[Path] = []
    for root, dirs, files in os.walk(repo):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for fname in files:
            p = (Path(root) / fname).resolve()
            if p.suffix in CODE_EXTS and p.is_file():
                out.append(p)
    return sorted(out)


def _display_rel(path: Path, repo: Path) -> str:
    try:
        return path.resolve().relative_to(repo.resolve()).as_posix()
    except ValueError:
        return str(path)


def scan_code_files(
    repo: Path,
    files: list[Path],
    added_lines: dict[Path, set[int]] | None = None,
) -> list[dict[str, Any]]:
    hits: list[dict[str, Any]] = []
    self_resolved = Path(__file__).resolve()

    for p in files:
        if p.resolve() == self_resolved:
            continue
        try:
            lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue

        rel = _display_rel(p, repo)
        file_added = added_lines.get(p.resolve()) if added_lines is not None else None
        clamped_vars: dict[str, int] = {}

        for idx, line in enumerate(lines, start=1):
            stripped = line.strip()
            if stripped.startswith(("#", "//", "*")):
                continue

            m_c = CLAMP_ASSIGN_RE.search(line)
            if m_c:
                clamped_vars[m_c.group(1)] = idx

            m_t = TELEMETRY_OBS_RE.search(line)
            if m_t:
                metric_name, src_var = m_t.group(1), m_t.group(2)
                c_line = clamped_vars.get(src_var)
                if c_line is not None and 0 <= (idx - c_line) <= 15:
                    hits.append({
                        "kind": "tautological_post_clamp_metric",
                        "severity": "P0_CLUE",
                        "location": f"{rel}:{idx}",
                        "detail": (
                            f"`{metric_name}` records `{src_var}` after clamping on line "
                            f"{c_line} — gate cannot fail on raw out-of-bounds input."
                        ),
                    })

            if EMPTY_EXCEPT_RE.match(line) or EMPTY_CATCH_RE.search(line):
                hits.append({
                    "kind": "silent_error_swallow",
                    "severity": "P1_CLUE",
                    "location": f"{rel}:{idx}",
                    "detail": f"Silent empty exception/catch block at `{rel}:{idx}`.",
                })

            # Only flag test/gate bypasses on newly added diff lines (or explicit full scan
            # of test files) to avoid noise on legacy code.
            is_test_file = any(tok in p.name.lower() for tok in ("test", "spec", "verify", "valid"))
            in_diff = file_added is not None and idx in file_added
            if (in_diff or (file_added is None and is_test_file)) and TEST_BYPASS_RE.search(line):
                hits.append({
                    "kind": "gate_or_test_bypass",
                    "severity": "P1_CLUE",
                    "location": f"{rel}:{idx}",
                    "detail": f"Potential test/gate bypass marker at `{rel}:{idx}`.",
                })

    return hits


def _parse_gif_header_and_delay_ms(gif_path: Path) -> tuple[int, int, int] | None:
    """Stdlib-only GIF87a/89a logical dimensions and first-frame delay (ms)."""
    try:
        raw = gif_path.read_bytes()
    except OSError:
        return None
    if len(raw) < 13 or raw[:6] not in (b"GIF87a", b"GIF89a"):
        return None
    width, height = struct.unpack_from("<HH", raw, 6)
    delay_ms = 0
    # Scan for Graphic Control Extension: 0x21 0xF9 0x04 <packed> <delay_lo> <delay_hi>
    pos = 13
    packed = raw[10]
    if packed & 0x80:
        gct_size = 3 * (1 << ((packed & 0x07) + 1))
        pos += gct_size
    while pos + 8 <= len(raw):
        if raw[pos] == 0x21 and raw[pos + 1] == 0xF9 and raw[pos + 2] == 0x04:
            delay_cs = struct.unpack_from("<H", raw, pos + 4)[0]
            delay_ms = delay_cs * 10
            break
        pos += 1
    return width, height, delay_ms


def _probe_video_stream(video_path: Path) -> tuple[int, int, float] | None:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return None
    try:
        out = subprocess.check_output(
            [
                ffprobe, "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=width,height,r_frame_rate",
                "-of", "json", str(video_path),
            ],
            stderr=subprocess.DEVNULL,
            timeout=5,
        ).decode("utf-8", errors="replace")
        st = json.loads(out)["streams"][0]
        w, h = int(st["width"]), int(st["height"])
        num_s, den_s = st["r_frame_rate"].split("/")
        fps = int(num_s) / max(1, int(den_s))
        return w, h, fps
    except Exception:
        return None


def scan_media_report(report_path: Path | None) -> list[dict[str, Any]]:
    hits: list[dict[str, Any]] = []
    if not report_path or not report_path.is_file():
        return hits
    try:
        rep = json.loads(report_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return [{
            "kind": "invalid_report_json",
            "severity": "P0_CLUE",
            "location": str(report_path),
            "detail": f"Could not parse validation report JSON: {exc}",
        }]

    if not isinstance(rep, dict):
        return hits

    pairs: list[tuple[str, str, str]] = []
    clips = rep.get("clips")
    if isinstance(clips, dict):
        for name, info in clips.items():
            if isinstance(info, dict) and info.get("mp4") and info.get("gif"):
                pairs.append((str(name), str(info["mp4"]), str(info["gif"])))
    media_pairs = rep.get("media_pairs")
    if isinstance(media_pairs, list):
        for idx, item in enumerate(media_pairs):
            if isinstance(item, dict) and item.get("source") and item.get("preview"):
                pairs.append((str(item.get("name", f"pair_{idx}")), str(item["source"]), str(item["preview"])))

    for name, src_str, prev_str in pairs:
        src_p = Path(src_str)
        prev_p = Path(prev_str)
        if not (src_p.is_file() and prev_p.is_file()):
            continue
        gif_info = _parse_gif_header_and_delay_ms(prev_p)
        vid_info = _probe_video_stream(src_p)
        if not (gif_info and vid_info):
            continue
        gw, gh, g_delay_ms = gif_info
        vw, vh, v_fps = vid_info
        gif_fps = (1000.0 / g_delay_ms) if g_delay_ms > 0 else 0.0
        if gw < vw * 0.85 or gh < vh * 0.85:
            hits.append({
                "kind": "media_preview_resolution_shrink",
                "severity": "P1_CLUE",
                "location": f"{name} ({prev_p.name})",
                "detail": f"Preview downsampled to {gw}x{gh} vs source {vw}x{vh}.",
            })
        if gif_fps > 0 and abs(gif_fps - v_fps) > 0.8:
            hits.append({
                "kind": "media_preview_fps_drift",
                "severity": "P2_CLUE",
                "location": f"{name} ({prev_p.name})",
                "detail": f"Preview delay={g_delay_ms}ms ({gif_fps:.2f}fps) drifts from source {v_fps:.2f}fps.",
            })
    return hits


def _run_self_test() -> int:
    """Deterministic positive-counterexample + zero-FP negative-corpus self-test."""
    with tempfile.TemporaryDirectory(prefix="imo-flywheel-sniffer-") as tmp:
        root = Path(tmp)

        # Positive counterexample corpus (MUST trigger all 3 code clue classes).
        bad_py = root / "bad_test.py"
        bad_py.write_text(
            "def eval_gate(raw_val):\n"
            "    clamped_val = max(0.0, min(10.0, raw_val))\n"
            "    max_observed_drift = max(0.0, abs(clamped_val))\n"
            "    try:\n"
            "        check(max_observed_drift)\n"
            "    except ValueError: pass\n"
            "    passed = True\n"
            "    return passed\n",
            encoding="utf-8",
        )
        bad_js = root / "bad.ts"
        bad_js.write_text(
            "try { run(); } catch (err) { }\n",
            encoding="utf-8",
        )

        # Negative safe corpus (MUST yield zero false positives).
        good_py = root / "good_module.py"
        good_py.write_text(
            "def eval_gate(raw_val):\n"
            "    max_observed_drift = max(0.0, abs(raw_val))\n"
            "    clamped_val = max(0.0, min(10.0, raw_val))\n"
            "    try:\n"
            "        return clamped_val, max_observed_drift\n"
            "    except ValueError as exc:\n"
            "        raise RuntimeError('invalid') from exc\n",
            encoding="utf-8",
        )

        bad_hits = scan_code_files(root, [bad_py, bad_js])
        bad_kinds = {h["kind"] for h in bad_hits}
        expected_kinds = {
            "tautological_post_clamp_metric",
            "silent_error_swallow",
            "gate_or_test_bypass",
        }
        missing = expected_kinds - bad_kinds
        if missing:
            print(f"[precheck_sniffer self-test] FAILED: missed {sorted(missing)}", file=sys.stderr)
            return 1

        good_hits = scan_code_files(root, [good_py])
        if good_hits:
            print(f"[precheck_sniffer self-test] FAILED: false positives on safe corpus: {good_hits}", file=sys.stderr)
            return 1

        # Verify stdlib GIF header + delay parser on a minimal synthetic GIF89a (320x180, 20ms=50fps).
        gif = root / "sample.gif"
        gif.write_bytes(
            b"GIF89a"
            + struct.pack("<HHBBB", 320, 180, 0x00, 0, 0)
            + b"\x21\xF9\x04\x00" + struct.pack("<H", 2) + b"\x00\x00"
            + b"\x3B"
        )
        parsed = _parse_gif_header_and_delay_ms(gif)
        if parsed != (320, 180, 20):
            print(f"[precheck_sniffer self-test] FAILED: GIF parse got {parsed}", file=sys.stderr)
            return 1

    print("[precheck_sniffer self-test] ok")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Deterministic anti-cheat & diff-health precheck sniffer"
    )
    parser.add_argument("--repo", default=".", help="Target repository directory")
    parser.add_argument("--base", default="", help="Optional git base ref for diff-scoped scan")
    parser.add_argument("--all", action="store_true", help="Scan all code files instead of git diff")
    parser.add_argument("--report", default="", help="Optional validation JSON report path")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    parser.add_argument("--self-test", action="store_true", help="Run built-in deterministic self-test")
    args = parser.parse_args()

    if args.self_test:
        return _run_self_test()

    repo = Path(args.repo).resolve()
    rep_p = Path(args.report).resolve() if args.report else None

    files: list[Path] = []
    added_lines: dict[Path, set[int]] | None = None
    if repo.is_dir():
        if not args.all and _is_git_repo(repo):
            files, added_lines = _git_changed_files_and_added_lines(repo, args.base or None)
        else:
            files = _collect_all_code_files(repo)

    hits: list[dict[str, Any]] = []
    if repo.is_dir():
        hits.extend(scan_code_files(repo, files, added_lines))
    hits.extend(scan_media_report(rep_p))

    p0_clues = sum(1 for h in hits if h["severity"] == "P0_CLUE")
    p1_clues = sum(1 for h in hits if h["severity"] == "P1_CLUE")
    payload = {
        "schema_version": SCHEMA_VERSION,
        "repo": str(repo),
        "files_scanned": len(files),
        "total_clues": len(hits),
        "p0_clues": p0_clues,
        "p1_clues": p1_clues,
        "clues": hits,
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(
            f"[precheck_sniffer] scanned {len(files)} file(s) in {repo.name} -> "
            f"{len(hits)} clue(s) (P0={p0_clues}, P1={p1_clues})"
        )
        for h in hits:
            print(f"  - [{h['severity']}] {h['kind']} @ {h['location']}: {h['detail']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
