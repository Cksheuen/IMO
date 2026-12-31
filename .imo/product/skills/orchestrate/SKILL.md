---
name: orchestrate
description: >-
  Main is the manager/coordinator by default: plan, lock file ownership,
  dispatch, review diffs, and verify centrally. Auto-trigger without waiting
  when >=2 independent tracks/modules/bugs/audits exist (并行开发、多问题修复、
  跨模块改造、多路排查/调研/审查、swarm、orchestrate、提速). Routes parallel reads
  to research subagents (or read-only swarm-lite), clean parallel writes to
  swarm-lite --tasks-file --write --worktree, and dirty files to exclusive
  subagents via local cus governor config.
---

# Orchestrate — Automatic Parallel Delivery

**Main manages by default**: plan, lock ownership, dispatch, review diffs, verify centrally. Auto-fan-out at **>= 2 independent tracks/modules/bugs/audits** (never use "< 2 min" to serialize).

## Routing

| Task Shape | Route |
| :--- | :--- |
| **>= 2 clean write slices** | `swarm-lite --tasks-file --write --worktree` |
| **Dirty files (no clean branch)** | Exclusive-ownership subagents (1 writer/file) |
| **>= 2 read/debug/audit angles** | Parallel `research` subagents or read-only `swarm-lite` |
| **Mixed build + audit** | Dual-pool fan-out (`--write --worktree` + `role: "research"`) |
| **1-file trivial edit/read** | Direct / single bounded worker |

## Five Hard Rules

1. **Micro-slices**: Map files + `git status -s` first. 1 writable file = 1 worker (`1–3` files, `< 500` LOC diff, `< 15` turns).
2. **Local routing**: Omit `provider`/`model` by default (`~/.config/swarm-lite/config.json`); keep `cus governor`, never `--bare`, flat 2-tier only.
3. **Zero heavy builds in worktrees**: Never run `pnpm/npm install` or search `vitest`/`tsc` inside worktrees. Workers run `git diff --check` (or zero-dep `node --test`); Main verifies centrally.
4. **Async + salvage**: Launch async (no polling). On `FAIL`/`max_turns`, inspect worktree `git diff` and salvage finished edits via patch first.
5. **Central verify**: Review every line before `git apply`, preserve dirty work, send tight `delta_context` on failures, and run affected checks centrally.

## 4-Phase Flow

1. **Scout & Slice** → map files, dirty state, exclusive slices.
2. **Fan-Out** → write scratch `tasks.json`; run `swarm-lite --tasks-file <file> --cwd <repo> [--write --worktree] --run-name <slug>`.
3. **Salvage & Integrate** → review diffs, `git apply --check && git apply`.
4. **Central Verify** → run targeted checks once; report slices and links.

Playbook: [references/playbook.md](references/playbook.md); concurrency caps: `relay-swarm`.
