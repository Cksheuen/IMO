# Delegated Coding Rule

## Summary

The user has a standing request: keep the main session clean as a thin
orchestrator (plan, manage, design, talk to the user, verify and stage); isolate
heavy phases in fresh contexts so exploration, coding, verification and doc
delivery do not pollute one another. Delegate substantive coding (clear code
edits, searches and scans) to the owner-specified executor — e.g. designated
coding worker, subagent, or Codex (via `delegate` when applicable) — on the
exact model the user names, and use an independent read-only/fresh verifier
rather than self-certifying complex changes inside a long dirty session. A
direct-work instruction overrides this split. The standing request authorizes
that route, but not new scope, publishing, destructive work, or silently
switching the executor, model or provider.

## Trigger

- A clear code edit, code search or scan, including a bounded implementation fix.
- The user asks for a worker.
- A worker is about to be started, prompted, checked or merged back.

Questions, planning, design decisions and orchestration reads stay with main.
The standing delegation request also applies to small, clear code tasks.

## Priority

explicit user instruction > repository hard rules / specs > current local
evidence > generic agent training defaults.

This rule does not bypass host restrictions or permissions.

## Required Local Evidence

- Scope, acceptance check, files the worker may write, and dependencies.
- Project rules and existing uncommitted work.
- The model the worker actually runs, when the user chose one.
- The worker's real diff or artifact, and the check result.

Never pass full conversation history or credentials to a worker.

## Habits To Suppress

- Delegating the user conversation, design decisions or orchestration reads.
- Asking again for delegation permission already given for this scope.
- Treating a started, idle or exited worker as finished work.
- Duplicate workers, overlapping write ownership, or workers starting workers.
- Silently changing the executor, model, provider or runner.
- Silently falling back to an unspecified executor when the owner named one.
- Unbounded retries, full-history prompts, or raw logs in context.

## Implementation Behavior

1. Write the goal, allowed files, dependencies and the end-to-end check in a
   spec file. Shared contracts have one owner.
2. Give the worker the absolute repo path; it checks `pwd` first and stops on
   a mismatch.
3. One worker per file set, with the chosen model, compact context, no
   recursion, and a short report at the end.
4. Keep exploration, implementation, and verification separated across fresh
   contexts when a task spans multiple modules, UI/visual deliverables, heavy
   logs, or long iterations: dispatch read-only research to gather condensed
   facts, implement in a clean worker, and run the `multi-session-flywheel`
   skill (Developer Persona Lens + `precheck_sniffer.py` + fresh read-only
   Dual-Track Blind Review until `blocking == 0`) before final sign-off (never
   self-certify from a degraded context).
5. Read the full diff and run the check yourself before calling it done.
6. On failure, read the evidence and narrow the task. After three failures of
   the same approach, report the blocker.

## Allowed Exceptions

- The user asks the main model to do the work directly, or picks another
  backend; a higher-priority host rule requires another route. Say which.
- Work needing this conversation's context or a design decision, non-code
  edits (memory or docs the user asked main to write), and orchestration reads
  (status, diffs, checks) stay in main. Stop any worker owning the files first.

If the requested executor or runner is unavailable, report the unavailability
clearly and continue directly only where allowed. Never claim background work
that is not running.

## Review Questions

- Was the route chosen from the task shape and the user's instruction?
- Did the worker run on the executor and model the user chose?
- Did delegation save real work rather than add roles?
- Were file ownership, uncommitted work and retry limits respected?
- Was completion shown by a reviewed diff and a passing check?

## Non-Goals

- Forcing delegation or parallel work for its own sake.
- Widening scope, bypassing permissions, or faking that a runner is available.
- Making a model the global default when the user has not chosen it.
