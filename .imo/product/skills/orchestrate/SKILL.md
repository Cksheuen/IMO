---
name: orchestrate
description: >-
  Main is the manager/coordinator by default: plan, lock file ownership,
  dispatch, review diffs, and verify centrally. Never wait for the user to ask
  for orchestration when >=2 independent tracks/modules/bugs/audits exist
  (并行开发、多问题修复、跨模块改造、多路排查/调研/审查、swarm、orchestrate、提速).
  Fast dual routing: parallel native `research` subagents (or bounded read-only
  `swarm-lite`) for multi-angle reads/audits; `swarm-lite --tasks-file --write
  --worktree` for parallel write slices in clean files, plus exclusive-ownership
  subagents for dirty files that cannot branch cleanly from HEAD. Local-configured
  workers via `cus governor`.
---

# Orchestrate — Automatic Parallel Delivery

**Main is the manager/coordinator by default**: plan, lock file ownership, dispatch, review diffs, verify centrally. Keep Main thin and fan out independent slices before serial work (>90% cache, zero write collisions).

## Auto-Trigger Gate

Never wait for the user to ask for orchestration when **>= 2 independent tracks/modules/bugs/audits** exist.

| Task Shape | Route |
| :--- | :--- |
| **>= 2 independent write slices** (distinct clean files/modules/bugs/repos) | **Auto-dispatch `swarm-lite --tasks-file --write --worktree`** |
| **Dirty working-tree files cannot be branched cleanly from HEAD** | **Exclusive-ownership subagents**, one writer per file; never overlap dirty edits |
| **>= 2 independent read/debug/audit/review angles** | **Parallel native `research` subagents** for fast read-only audits, or bounded `swarm-lite --tasks-file` (`role: "research"`, `read_only: true`) |
| **Mixed build + audit/research** | **Dual-pool single fan-out** (`--write --worktree` + `role: "research"` via `cus governor`) |
| **1-file trivial read/edit only** | Direct execution / single bounded worker |

Never use **"< 2 min"** as an excuse to serialize multi-file or multi-track work.

## Five Hard Rules

1. **Context first, micro-slices second**: Map files + dirty work (`git status -s`) first. **One writable file = one worker**; keep each slice to **1–3 files (< 500 LOC diff)** (< 15 turns).
2. **Local-configured routing (never hardcode)**: Omit `provider`/`model` by default so `swarm-lite` resolves `~/.config/swarm-lite/config.json` (`worker_provider` / `research_provider`). Override only when explicitly requested; keep `cus governor` active, never use `--bare`, flat 2-tier only.
3. **Zero heavy installs/tests in worktrees**: Never run `pnpm/npm install` or search for `vitest`/`tsc` inside worktrees. Workers run `git diff --check` (or zero-dep `node --test`) and exit; Main verifies once centrally.
4. **Non-blocking dispatch + salvage**: Launch `swarm-lite` asynchronously (no polling loops). On `FAIL(exit_1)` / `max_turns`, inspect worktree `git diff` first and salvage finished edits via patch before fixing only the tail.
5. **Delta-context fixer & real verify**: Review every line before `git apply`, preserve dirty work, send tight `delta_context` on failures, and pass affected checks centrally before reporting.

## 4-Phase Flow

1. **Scout & Slice**: map files, dirty state, and exclusive micro-slices.
2. **Fan-Out**: write `tasks.json` in scratch dir; run `swarm-lite --tasks-file <file> --cwd <repo> [--write --worktree] --run-name <slug>`.
3. **Salvage & Integrate**: review diffs, `git apply --check && git apply`, wire small gaps.
4. **Central Verify**: run targeted tests/typecheck once; report slices, counts, and file links.

See [references/playbook.md](references/playbook.md) (templates, salvage, sizing, `delta_context`) and `relay-swarm` (concurrency caps & circuit breaker).
