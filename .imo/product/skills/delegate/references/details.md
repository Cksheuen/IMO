# Delegate Reference Details

## Provider, Model, and Permission Notes

- Pass the exact model and effort the user names: `astra-xhigh` means
  `--model gpt-6-astra --effort xhigh`. With neither named, omit both for
  `gpt-6-astra` and the Codex config's default effort. Use `--read-only` for
  scans and reviews.
- Workers keep configured Codex permission profiles; if a check must write
  outside `<repo>`, append `-- --add-dir <dir>`.
- Non-OpenAI providers (e.g. `deepseek-flash`) work as configured: with API-key
  login and no stored key, `start_worker.py` passes the active provider's
  `experimental_bearer_token` to the worker pane as `CODEX_API_KEY`. If Codex
  exits at launch, fix the printed failure cause instead of retrying.
- For large or risky changes, give the worker a git worktree so the user's live
  files stay untouched.

## Codex App Worker (`--app`)

Add `--app` (no Herdr needed) when the user asks for Codex App or when not
inside Herdr. The worker becomes a thread named `<name>` on the shared local
app-server daemon (started if needed), using the same model, effort, sandbox,
`imo-worker` settings, and lean IMO context. Start settings persist in
`$CODEX_HOME/imo-app-workers.json` so every prompt reapplies them. Ready JSON
includes `thread_id` and `app_url` (`codex://threads/<id>`); share `app_url`
with the user to open the worker in Codex App. Only `-- --add-dir <dir>` extras
apply.

`codex_app.py prompt` prints JSON with `status` and `final_message`; exit `124`
means still running (prompt again later or open `app_url`), exit `3` means the
worker is waiting on an approval or question shown in `request`.

## Example

Spec `task-a.md`: "Delete skills X and Y from `.imo/product/skills/` and
`skills/`, remove them from `modules.json` and verify, keep `./imo verify`
green, do not commit, report in 15 lines." Worker finished in 2 minutes;
coordinator checked `git status`, read the diffs of edited files, re-ran
`./imo verify`, then reported to the user.
