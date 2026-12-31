# Delegated Coding Rule

## Summary

The user has a standing request: keep Main thin as coordinator/manager (plan,
decompose, design, talk to user, review diffs, verify, stage) and isolate heavy
phases in fresh contexts. At `>=2` independent write slices or `>=2` independent
read/audit/review angles, automatically fan out in parallel via `orchestrate`
before serial Main work: read-only research subagents for investigation/audit/review,
and `swarm-lite --write --worktree` for implementation slices with exclusive
file/resource ownership. Delegate substantive coding (edits, searches, scans) to
the owner-specified executor (coding worker, subagent, or Codex via `delegate`)
on the exact named model, and use a fresh read-only verifier instead of
self-certifying in a dirty session. Explicit direct-work instructions override.
Standing authorization never widens scope, publishes, deletes data, or silently
switches executor, model, or provider.

## Trigger

- Any clear code edit, search, or scan, including bounded fixes.
- `>=2` independent write slices or `>=2` independent read/audit/review angles
  (auto-fan-out before serial work).
- The user requests a worker, or a worker is started, prompted, checked, or
  merged back.

Questions, planning, design decisions, coordination, and final integrated
diff/check review stay in Main; only 1-file trivial lookups avoid fan-out.

## Priority

explicit user instruction > repository hard rules / specs > current local
evidence > generic agent training defaults.

Repository implementation rules bind every worker, but they do not override
parallel orchestration by implying a serial exploration or review workflow.
For this fan-out choice, only an explicit repository restriction on concurrent
writes to the same resource blocks otherwise independent parallel work. This
rule does not bypass host restrictions or permissions.

## Required Local Evidence

- Scope, acceptance check, files the worker may write, and dependencies.
- Project rules and existing uncommitted work.
- The model the worker actually runs, when the user chose one.
- The worker's real diff or artifact, and the check result.

Never pass full conversation history or credentials to a worker.

## Habits To Suppress

- Delegating the user conversation, design decisions, worker coordination or
  the final integrated diff/check review.
- Keeping `>=2` independent read/audit/review angles serial in Main instead of
  fanning them out in parallel.
- Asking again for delegation permission already given for this scope.
- Treating a started, idle or exited worker as finished work.
- Duplicate workers, overlapping write ownership, or workers starting workers.
- Silently changing the executor, model, provider or runner.
- Silently falling back to an unspecified executor when the owner named one.
- Unbounded retries, full-history prompts, or raw logs in context.

## Implementation Behavior

1. Decompose first and apply the fan-out threshold above. At `>=2` independent
   slices or angles, invoke `orchestrate` before serial Main exploration or
   implementation. Use read-only research agents for parallel investigation,
   audit and review; use `swarm-lite --write --worktree` for parallel write
   slices. Assign every writer exclusive files/resources, and give shared
   contracts one owner.
2. Write each worker's goal, allowed files, dependencies and end-to-end check
   in a spec or compact delta context. Never pass full conversation history.
3. Give the worker its assigned absolute repo/worktree path; it checks `pwd`
   first and stops on a mismatch.
4. One worker per file set, with the chosen model, compact context, no
   recursion, and a short report at the end.
5. Keep exploration, implementation, and verification separated across fresh
   contexts when a task spans multiple modules, UI/visual deliverables, heavy
   logs, or long iterations: dispatch read-only research to gather condensed
   facts, implement in a clean worker, and run the `multi-session-flywheel`
   skill (Developer Persona Lens + `precheck_sniffer.py` + fresh read-only
   Dual-Track Blind Review until `blocking == 0`) before final sign-off (never
   self-certify from a degraded context).
6. Read the full diff and run the check yourself before calling it done.
7. On failure, read the evidence and narrow the task. After three failures of
   the same approach, report the blocker.

## Allowed Exceptions

- The user asks the main model to do the work directly, or picks another
  backend; a higher-priority host rule requires another route. Say which.
- Work needing this conversation's context or a design decision, non-code
  edits (memory or docs the user asked main to write), and coordination reads
  (worker status, integrated diffs, checks) stay in main. Stop any worker
  owning the files first.
- Fewer than two independent slices or angles, or hard dependencies that make
  the work inherently serial, do not require fan-out.

If the requested executor or runner is unavailable, report the unavailability
clearly and continue directly only where allowed. Never claim background work
that is not running.

## Review Questions

- Was the route chosen from the task shape and the user's instruction?
- Did qualifying write slices or read/audit/review angles fan out before serial
  Main work?
- Did the worker run on the executor and model the user chose?
- Did delegation save real work rather than add roles?
- Were file ownership, uncommitted work and retry limits respected?
- Was completion shown by a reviewed diff and a passing check?

## Non-Goals

- Forcing delegation or parallel work for its own sake when there are fewer
  than two independent slices or angles; never use that as a reason to keep
  qualifying work serial.
- Widening scope, bypassing permissions, or faking that a runner is available.
- Making a model the global default when the user has not chosen it.
