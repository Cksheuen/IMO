# Invariant-First Testing

## Summary

Prefer small, deterministic, mathematically grounded tests and executable guards over brittle example-only tests or unbounded random fuzzing. Prove state-machine reachability and safety fences with bounded BFS, exhaustively cover classification/approval matrices, assert algebraic invariants with bounded deterministic property corpora, lock legacy debt with single-direction ratchets, and enforce privacy and architecture boundaries as runnable checks.

## Trigger

Apply whenever adding or modifying:
- Stateful controllers, daemons, lifecycles, or multi-step workflows
- Classifiers, routers, parsers, permission checks, or approval gates
- Text/wire/config transforms, normalizers, or serializers
- Public repositories, shared contracts, or architectural boundaries

## Priority

1. Explicit user instruction
2. Repository hard rules or specifications
3. Local neighboring test patterns and fixtures
4. Generic model testing defaults

## Required Local Evidence

Before writing tests, inspect:
- The real state enum, event set, and transition function (never test a hand-copied mock of the transition table)
- Neighboring test runners, fixture helpers, and existing contract/guard scripts
- Risky boundaries: approval gates, permission checks, external side effects, size/budget limits, and privacy rules

## Habits To Suppress

- Writing only 2–3 happy-path examples for a multi-state machine or routing gate
- Testing constant literals or mocked copies instead of the real implementation
- Adding fixed `sleep()` calls where a fake clock or event wait works
- Using unbounded random fuzzing that flakes in CI or hides counterexamples
- Relying on prose documentation to prevent privacy leaks, weak types, or layer violations
- Claiming a test proved a safety fence when the guarded state was never actually reached (vacuous pass)

## Implementation Behavior

1. **Bounded-BFS State-Machine Closure (Reachability + Safety Fences)**
   - Drive the real state machine / controller with a small bounded BFS over `(state, event)` transitions (typically depth 4–6, `< 2s`).
   - Always assert an anti-vacuous reachability probe (`Probe_Reached`): prove every legal operational state is actually reached from the initial state.
   - Assert safety fences across every visited transition and path (for example: no path exits an approval gate without explicit approval; no stream opens while disabled/disconnected; teardown flushes open state without data loss).

2. **Exhaustive Combinatorial Safety Matrices**
   - For gating, triage, or permission logic with bounded dimensions (e.g., `category x risk x confidence x scope`), test the full Cartesian product in one loop rather than cherry-picking cases.
   - Explicitly assert fail-closed defaults on low confidence, malformed input, and out-of-scope triggers.

3. **Bounded Deterministic Property Tests**
   - For parsers, serializers, normalizers, and wire/snapshot codecs, build a small fixed adversarial corpus (duplicate keys, escapes, empty/oversized inputs, mixed scripts, boundary characters) and assert algebraic properties:
     - Round-trip agreement (`decode(encode(x)) == x`)
     - Idempotency (`f(f(x)) == f(x)`)
     - Boundary purity (unrelated tokens/keys stay untouched)
     - Monotonicity and strict bounds (progress, confidence `[0, 1]`, size/budget ceilings)
   - Keep the entire suite deterministic and under a second so it runs on every edit.

4. **Single-Direction Count Ratchets & Rule Non-Relaxation**
   - When legacy debt cannot be eliminated in one pass (fixed sleeps in tests, hard-coded style literals, weak contract types, unmigrated prompts), record per-file counts in a committed baseline that may only stay flat or decrease; every new file starts at `0`.
   - For guardrails, filters, and approval rules, enforce **monotonic safety (non-relaxation)**: $\forall x: \text{BaseBlock}(x) \Rightarrow \text{NewBlock}(x)$ unless explicitly exempted. Bind every hard rule to a failing-before-passing positive counterexample (must block) paired with a negative safe corpus (zero false positives); never relax an existing guard just to silence noise, and never put high-false-positive prose heuristics into hard blockers.

5. **Executable Privacy & Architecture Guards**
   - Enforce repository privacy (no local user paths, private IPs, secrets, or internal org identifiers) and module/layer boundaries inside the repo's verify command so violations fail fast before push.

## Allowed Exceptions

- Purely cosmetic copy/layout edits with no state, parsing, or boundary logic do not need BFS or property matrices.
- Live hardware, external API, or visual UI checks may use targeted integration/screenshot tests alongside unit invariants.
- When a repository already mandates a specific test framework or ratchet format, follow its exact harness.

## Review Questions

- Could a forbidden transition or gate bypass still exist on a 2–3 step sequence that individual unit tests missed?
- Did the test prove the guarded state is actually reachable (no vacuous pass)?
- Would a malformed input, timeout fallback, or out-of-scope message fail closed?
- Are privacy and boundary rules enforced by a runnable check rather than a comment?

## Non-Goals

- Replacing fast unit tests with slow end-to-end suites or flaky randomized fuzzers
- Requiring formal theorem provers or heavy external property-testing dependencies
- Duplicating an existing repository's guard scripts when extending them in place suffices
