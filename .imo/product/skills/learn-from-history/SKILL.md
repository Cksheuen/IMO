---
name: learn-from-history
description: Reads past Claude Code and Codex sessions to find user corrections, preferences and repeated requests. Use when the user asks to learn from history, review past sessions, or make agents fit their working style better.
---

# Learn from history

Skips exec runs (unless `--include-exec`) and `[delegated]` sessions. Covers Claude history and live + archived Codex sessions (`.jsonl` / `.jsonl.zst`).

1. **Window & scope**: Ask for time window and scope (all projects or one). Default to `last_run` in `~/.imo/history-last-run.json` (`{"last_run": "YYYY-MM-DD"}`); if missing, ask for a start date. Never advance `last_run` for partial/project-only runs.
2. **Extract**:
   ```bash
   python3 <skill-dir>/scripts/extract_user_messages.py --source both --since YYYY-MM-DD
   ```
   See [references/example.md](references/example.md) for `--until`, `--project`, `--max-chars`, `--with-reply`, and `--out` chunking flags.
3. **Mine real corrections**: Focus on explicit corrections ("no", "don't", "I said", "wrong"), stated preferences, and repeated frustration across distinct sessions. Verify each correction against the bounded slice after it (final edits, commits, acceptance). Never paste secrets/tokens.
4. **Report (`<= 15` candidates)**: Include one-line rule, evidence (date, session, short quote), scope (**all projects** / **project X**), and certainty. Label **source says (location)**, **we infer**, and **not checked**. One project does not prove a global preference.
5. **Save confirmed items only**: Route shared preferences to IMO (`imo learning profile import` or owning rule/skill) then `imo global install --apply`; route project decisions to project docs/memory (e.g. `icarus remember add "<line>" --confirmed` if present). Update existing entries instead of duplicating, re-read edits, update `last_run` only on confirmed full-scope runs, and never delete session history.
