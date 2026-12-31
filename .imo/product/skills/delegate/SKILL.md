---
name: delegate
description: Hands well-specified coding work (clear edits, mechanical changes, translations, read-only scans, a second-opinion review of a diff) to a Codex worker in a Herdr pane or a Codex App thread, then checks the result. Use to save the main agent's tokens and time when a task can be written down completely.
---

# Delegate to a Codex worker

You stay responsible: design, write the spec, check the result, and talk to the user. The worker only executes.

## Delegate or not

Delegate when the task fits in a short spec file, allowed files are clear, and results are checkable (tests, verify, diff). Keep it yourself when it needs conversation context, design decisions, user input, or tangled edits.

## Start a worker

```bash
python3 <skill-dir>/scripts/start_worker.py <name> --cwd <repo> [--model MODEL] [--effort LEVEL] [--read-only] [--app]
```

Run inside Herdr (or pass `--app` for a Codex App thread; details in [references/details.md](references/details.md)). The helper injects lean worker context, uses `imo-worker` when installed, skips startup prompts, and returns ready JSON. Never update Codex or trust hooks for the user. Pass the exact model/effort the user names (default `gpt-6-astra`), and use a git worktree for large/risky changes.

## Hand off

Write a short spec file: goal, allowed files, forbidden files, check command, "do not commit", and "end with a report of at most 15 lines". Start every worker prompt with `[delegated]` so `learn-from-history` distinguishes worker sessions:

```bash
herdr agent prompt <name> "[delegated] Read <spec-file> and carry it out exactly. End with the report." --wait --timeout 2400000
# Codex App worker:
python3 <skill-dir>/scripts/codex_app.py prompt <name> "[delegated] Read <spec-file> ..." --timeout 2400
```

Run parallel workers only on non-overlapping file sets; state ownership in each prompt.

## Check, Review, Finish

```bash
python3 <skill-dir>/scripts/worker_report.py <spec-file>
```

Treat the report as a claim, not proof: check `git status`, `git diff --stat`, run the check, and read the full diff. For second-opinion review, start a `--read-only` worker ("Review `git diff <base>` for bugs; list actionable file:line + why"). Close only panes you created (`herdr pane close <pane_id>`); if a worker pauses on an approval/question, ask the user first. See [references/details.md](references/details.md) for `--app`, provider auth, and examples.
