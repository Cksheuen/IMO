---
name: delegate
description: Hands well-specified coding work (clear edits, mechanical changes, translations, read-only scans, a second-opinion review of a diff) to a Codex worker in a Herdr pane or a Codex App thread, then checks the result. Use to save the main agent's tokens and time when a task can be written down completely.
---

# Delegate to a Codex worker

You stay responsible: you design, write the spec, check the result, and talk to the user. The worker only executes.

## Delegate or not

Delegate when the task fits in a short spec file, the files it may touch are clear, and the result can be checked (tests, a verify command, a diff). Keep it yourself when it needs this conversation's context, a design decision, the user's input, or edits tangled with your own.

## Start a worker

```bash
python3 <skill-dir>/scripts/start_worker.py <name> --cwd <repo> [--model MODEL] [--effort LEVEL]
```

`<skill-dir>` is this skill's directory. Run inside Herdr (or pass `--app`, below); the helper selects the split direction, injects lean worker context, uses `imo-worker` when installed, skips startup prompts, and returns ready JSON with the pane, model and effort. Never update Codex or trust hooks for the user.

- Pass the model and effort the user names: `astra-xhigh` means `--model gpt-6-astra --effort xhigh`. With neither named, omit both for `gpt-6-astra` and the Codex config's default effort. Use `--read-only` for scans and reviews.
- Workers keep configured Codex permission profiles; if a check must write outside `<repo>`, append `-- --add-dir <dir>`.
- Non-OpenAI providers (e.g. `deepseek-flash`) work as configured: with API-key login and no stored key, the helper passes the active provider's `experimental_bearer_token` to the worker pane as `CODEX_API_KEY`. If Codex exits at launch, the helper prints the pane's last lines; fix that cause instead of retrying.
- For large or risky changes, give the worker a git worktree so the user's live files stay untouched.

### Codex App worker

Add `--app` (no Herdr needed) when the user asks for Codex App, or when not inside Herdr. The worker becomes a thread named `<name>` on the shared local app-server daemon (started if needed), the engine and login the Codex App uses, with the same model, effort, sandbox, `imo-worker` settings and lean IMO context; its start settings are kept in `$CODEX_HOME/imo-app-workers.json` so every prompt reapplies them. The ready JSON adds `thread_id` and `app_url` (`codex://threads/<id>`); give the user that link to open the worker in Codex App. Only `-- --add-dir <dir>` extras apply.

## Hand off

Write the spec to a file: goal, files it may edit, files it must not touch, the check to run, "do not commit", and "end with a report of at most 15 lines". Then run in the background (you are woken when it ends):

```bash
herdr agent prompt <name> "[delegated] Read <spec-file> and carry it out exactly. End with the report." --wait --timeout 2400000
# Codex App worker:
python3 <skill-dir>/scripts/codex_app.py prompt <name> "[delegated] Read <spec-file> ..." --timeout 2400
```

`codex_app.py prompt` prints JSON with `status` and `final_message`; exit 124 means still running (prompt again later or open `app_url`), exit 3 means the worker waits on an approval or question shown in `request`.

Start every prompt to a worker with `[delegated]`, so `learn-from-history` can tell agent-written sessions from the user's own.

Two workers at once only when their file sets do not overlap; say so in each prompt.

## Check

```bash
python3 <skill-dir>/scripts/worker_report.py <spec-file>
```

The report is a claim, not proof. Check yourself: `git status`, `git diff --stat`, run the check, read the full diff. Send misses back to the same worker with the exact failure; fix code yourself only when the user asked for direct work.

## Second-opinion review

Start a worker with `--read-only` and prompt: "Review `git diff <base>` for bugs. List only actionable findings as file:line + why." Verify each finding before acting on it.

## Finish

Close the panes you created (`herdr pane close <pane_id>`); never close panes you did not create. Codex App worker threads stay in the App's history for the user. If a worker stops at an approval or question, read it (`herdr agent read`, or `request` from `codex_app.py`) and ask the user before answering.

## Example

Spec `task-a.md`: "Delete skills X and Y from `.imo/product/skills/` and `skills/`, remove them from `modules.json` and verify, keep `./imo verify` green, do not commit, report in 15 lines." Worker finished in 2 minutes; coordinator checked `git status` (63 deleted, 5 modified), read the diffs of the 5 edited files, re-ran `./imo verify`, then reported to the user.
