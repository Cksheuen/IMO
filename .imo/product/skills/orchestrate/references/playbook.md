# Orchestrate Playbook

Copy-ready templates for high-velocity, zero-conflict parallel `swarm-lite` orchestration. Load only when drafting a complex `tasks.json` or running a `delta_context` fix round.

## 1. Dual-Pool `tasks.json` Template (Local-Configured Routing)

Save under conversation scratch dir (e.g., `<artifact-dir>/scratch/swarm-tasks.json`), never inside a tracked repo directory.
Omit `provider` / `model` by default so `swarm-lite` resolves `~/.config/swarm-lite/config.json` (`worker_provider` for write slices, `research_provider` for `role: "research"` / `"review"` / `"audit"`). Only set `provider` or `model` when the user explicitly requests an override.

```json
[
  {
    "id": "slice-1-core-fix",
    "title": "Fix <module A> bug",
    "read_only": false,
    "objective": "Repo: /abs/path/to/repo. STRICT FILE OWNERSHIP: edit ONLY `path/a.ts` and `path/a.test.ts`. Do NOT touch any other files, do NOT run `pnpm install` or hunt for vitest in worktree, and do NOT commit.\n\nGoal:\n1. ...\n2. Add focused unit tests in `path/a.test.ts`.\n3. Run `git diff --check` and stop immediately once edits are complete.",
    "stop_condition": "Owned files edited cleanly and git diff --check passes."
  },
  {
    "id": "slice-2-audit",
    "title": "Read-only forensic check on <area>",
    "role": "research",
    "read_only": true,
    "objective": "Read-only audit (DO NOT modify files). Inspect <files/logs> and return <= 30 lines of verified facts with exact counts and file:line pointers.",
    "stop_condition": "Concise fact-only report returned."
  }
]
```

## 2. Launch & Salvage Commands

```bash
# 1. Inspect local configured providers & governor health (optional quick check)
cus list -cc
cus governor --status --json

# 2. Fan out write + research dual-pool in isolated worktrees
# Uses ~/.config/swarm-lite/config.json defaults; add --worker-provider / --research-provider only if user explicitly specifies them
swarm-lite \
  --tasks-file /abs/path/to/scratch/swarm-tasks.json \
  --cwd /abs/path/to/repo \
  --write --worktree \
  --run-name <short-slug>

# 3. Export & salvage ALL worktree diffs (even workers that hit max_turns)
RUN_DIR=~/swarm-lite/runs/<timestamp>-<slug>
for wt in "$RUN_DIR"/worktrees/*; do
  name=$(basename "$wt")
  git -C "$wt" diff > "/tmp/$name.patch"
  echo "=== $name ==="
  git -C "$wt" diff --stat
done

# 4. Review each patch, then apply cleanly to primary workspace
git apply --check /tmp/worker_*.patch && git apply /tmp/worker_*.patch
```

## 3. Micro-Slice Sizing Rubric

| Indicator | Too Fat (risks `max_turns=25`) | Well-Sized (converges in 6–14 turns) |
| :--- | :--- | :--- |
| Owned files per worker | 5+ files across layers | 1–3 tightly coupled files |
| Distinct goals per worker | 3+ features + full test suite | 1–2 cohesive changes + targeted test cases |
| Verification inside worktree | Installing deps / running full vitest | `git diff --check` (or `node --test` for zero-dep JS) |
| Shared schema / contract file | Edited by multiple workers | Owned by 1 worker; downstream slices read contract from prompt |

## 4. `delta_context` Fixer Format

When central verification fails after merge, dispatch a single targeted fixer with exact failure evidence—never send full history or blind retries:

```json
{
  "file": "apps/core-service/src/.../target.ts",
  "lines": "140-165",
  "failing_command": "pnpm --filter @eva/core-service exec vitest run tests/.../target.test.ts",
  "root_cause": "Exact mismatch observed in test output",
  "required_change": "Minimal fix preserving all invariants",
  "forbidden_files": ["all other files"]
}
```
