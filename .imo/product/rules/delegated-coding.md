# Delegated Coding Rule

## Summary

The user has a standing request: keep the main session clean as a thin
coordinator/manager by default (plan, decompose, manage, design, talk to the
user, verify and stage); isolate heavy phases in fresh contexts so exploration,
coding, verification and doc delivery do not pollute one another. Whenever the
request has `>=2` independent write slices or `>=2` independent
read/audit/review angles, automatically fan out in parallel through
`orchestrate` before serial Main work: use read-only research subagents for
investigation, audit and review, and `swarm-lite --write --worktree` for
implementation slices, with exclusive file/resource ownership for every
writer. Delegate substantive coding (clear code edits, searches and scans) to
the owner-specified executor — e.g. designated coding worker, subagent, or
Codex (via `delegate` when applicable) — on the exact model the user names, and
use an independent read-only/fresh verifier rather than self-certifying
complex changes inside a long dirty session. A direct-work instruction
overrides this split. The standing request authorizes that route, but not new
scope, publishing, destructive work, or silently switching the executor, model
or provider.

## Trigger

- A clear code edit, code search or scan, including a bounded implementation fix.
- At least two independent write slices, or at least two independent
  read/audit/review angles: automatic parallel fan-out before serial
  exploration or implementation.
- The user asks for a worker.
- A worker is about to be started, prompted, checked or merged back.

Questions, planning, design decisions, worker coordination and the final
integrated diff/check review stay with Main. Only one-file trivial lookups
stay in Main instead of fanning out; substantive searches and multi-angle
investigations are delegated. The standing delegation request also applies to
small, clear code tasks.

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
