---
name: orchestrate
description: >-
  Default parallel task orchestrator for everyday engineering work. Auto-trigger
  whenever a request involves 2+ independent modules, files, bugs, repos,
  reviews, audits, or multi-step fixes where parallel execution cuts wait time
  (并行开发、多问题修复、跨模块改造、多路排查/调研/审查、swarm、orchestrate、提速减少等待).
  Combines a thin Main Coordinator (plan, lock file ownership, review diffs,
  verify in main repo) with local-configured dual-pool `swarm-lite` workers
  (isolated worktrees for bounded code slices; read-only role=research for
  investigation and blind review) via `cus governor`.
---

# Orchestrate — Automatic Parallel Delivery

Keep the main session thin (plan, contract, diff review, verification) and fan out every independent slice in parallel **before** doing serial work, cutting wall-clock wait time by 3–5× while preserving >90% prompt cache and zero write collisions.

## Auto-Trigger Decision Gate (Evaluate First on Every Non-Trivial Task)

| Task Shape | Route | Why |
| :--- | :--- | :--- |
| **>= 2 independent write slices** (distinct files/modules/bugs/repos) | **Auto-dispatch `swarm-lite --tasks-file --write --worktree`** | Parallel edits in isolated worktrees using local `worker_provider`; zero file collision; main stays free |
| **>= 2 independent read/debug/audit/review angles** | **Auto-dispatch `swarm-lite --tasks-file`** (`role: "research"`, `read_only: true`) | Parallel evidence gathering via local `research_provider` without polluting main context |
| **Mixed build + audit/research** | **Dual-pool single fan-out** (`--write --worktree` + `role: "research"` slices) | Write and research pools run concurrently under `cus governor` without head-of-line blocking |
| **1–2 tightly coupled files or quick single lookup (< 2 min)** | Execute directly / single bounded worker | Avoid orchestration overhead when there is no real parallelism |

> **Coordinator Principle**: The user talks to one Coordinator (Main). Mid-flight interruptions, side bugfixes, or extra checks spawn independent parallel slices instead of blocking the main thread.

## Five Hard Engineering Rules

1. **Context first, micro-slices second**:
   - Main does minimal targeted search/reads to identify exact file paths, interfaces, and existing dirty work (`git status -s`), then freezes a compact ownership matrix.
   - **One writable file = one worker**. Never assign the same file to two write workers.
   - **Micro-slice for fast convergence (< 15 turns)**: keep each write slice to **1–3 tightly coupled files (< 300–500 LOC diff)** and 1–2 concrete goals. Split large fixes + big test suites into finer parallel slices rather than one fat task that hits `max_turns`.
2. **Local-configured model & provider routing (never hardcode)**:
   - **Never hardcode provider or model IDs** in tasks, scripts, or skills. Omit `provider` / `--worker-provider` / `--research-provider` by default so `swarm-lite` resolves the machine's local `~/.config/swarm-lite/config.json` (`worker_provider` for write slices, `research_provider` automatically when `role: "research"` / `"review"` / `"audit"`).
   - Only pass explicit `provider` / `model` overrides when the user explicitly names one; never silently substitute a different model/provider.
   - Respect `relay-swarm` safety redlines: personal dev only, `cus governor` active, never pass `--bare` (keep >90% cache), flat 2-tier (no recursive delegation).
3. **Zero heavy installs/tests inside worktrees**:
   - Isolated `git worktree` checkouts usually lack `node_modules` / build caches.
   - Explicitly instruct every write worker: **NEVER run `pnpm install` / `npm install` or burn turns hunting for `vitest`/`tsc` in a worktree**. Finish edits, run `git diff --check` (or lightweight `node --test` for zero-dep scripts), and exit immediately.
   - Main applies all patches to the primary repo and runs affected `vitest` / `tsc` / `build` **once centrally**.
4. **Non-blocking background dispatch + salvage partial worktrees**:
   - Launch `swarm-lite` in the background (`WaitMsBeforeAsync` short, react on completion—never poll in a loop) so Main can immediately answer follow-ups or prep verification while workers run.
   - Even if a worker exits `FAIL(exit_1)` (e.g. `error_max_turns`), **always inspect its worktree `git status -s` / `git diff` first**. Salvage finished edits via `git diff > patch` + `git apply`, and patch only the remaining tail—never discard working code and re-run from scratch.
5. **Delta-context fixer loop & real verification**:
   - Main reviews every line of every worktree diff before merging; never touch unrelated dirty work in the main checkout.
   - If central verification fails, construct a tight `delta_context` (exact `file:line`, failing assertion, root cause) and dispatch a bounded 1-round fix (or fix tiny wiring gaps in Main if < 20 lines).
   - Never claim done until affected local checks/tests pass in the real repo (avoid redundant full-repo runs when targeted checks prove the change).

## Standard 4-Phase Workflow

1. **Phase 1 — Scout & Slice (Main, 1–2 turns)**:
   - Run targeted searches + `git status -s` to map exact files, existing dirty work, and shared contracts.
   - Partition into mutually exclusive micro-slices (`id`, `read_only`, optional `role: "research"`, exact owned files, acceptance criteria, explicit no-`pnpm install` rule).
2. **Phase 2 — Parallel Fan-Out (`swarm-lite`)**:
   - Write `tasks.json` to conversation scratch dir (never pollute repo root).
   - Run `swarm-lite --tasks-file <tasks.json> --cwd <repo> --write --worktree --run-name <slug>` (omit `--write --worktree` for pure read-only swarms; pass provider/model flags only when explicitly requested by the user).
3. **Phase 3 — Salvage, Review & Integrate (Main)**:
   - Inspect every worktree diff (`git -C <wt> diff`), check for partial tails (`max_turns` cutoffs) and contract alignment across slices.
   - `git apply --check` && `git apply` into the main workspace; close any tiny integration wiring gaps.
4. **Phase 4 — Central Targeted Verify & Report (Main)**:
   - Run targeted unit tests, typecheck, and invariants once in the main repo.
   - Report concise summary: slices dispatched/merged, exact test pass counts, key file links, and any unverified boundaries.

## References

- `references/playbook.md`: copy-ready `tasks.json` dual-pool template, micro-slice sizing rubric, worktree salvage commands, and `delta_context` fixer format.
- `relay-swarm` skill: hardware concurrency caps, `cus governor` status checks, and circuit-breaker guardrails.
