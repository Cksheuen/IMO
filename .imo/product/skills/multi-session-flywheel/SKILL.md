---
name: multi-session-flywheel
description: Self-expanding multi-session delivery and blind adversarial review flywheel driven by developer-persona empathy. Use on multi-phase, complex coding, refactoring, UI/visual, or high-bar tasks to infer the developer's standards from past critiques and context, keep main as a thin coordinator, isolate execution in budgeted fresh workers, enforce Dual-Track Blind Review (closed contract + open-ended developer-empathy self-interrogation ending in <review-findings count="N" blocking="M"/>) until blocking=0, and snapshot milestone previews.
---

# Multi-Session Developer-Empathy Flywheel

Never build and self-certify a complex deliverable in one degrading session, and never let a blind reviewer tunnel-vision on a closed checklist while missing obvious flaws the developer would spot immediately.

## Roles & Budgets

| Role | Isolation | Responsibility | Output Contract |
| --- | --- | --- | --- |
| **Coordinator** (main) | Thin orchestrator | Persona Lens + Stage Spec, dispatch, ratchet blockers, previews, distill | Bounded spec, preview, final report (`blocking == 0`) |
| **Producer** (worker) | Fresh, budgeted | Preserve dirty edits, split by modality, run real checks/renders | Receipt (`<= 25` lines): files, commands, raw metrics, paths. **No self-approval.** |
| **Blind Reviewer** | Fresh read-only; **zero producer praise** | Audit sniffer clues, diffs, raw telemetry, rendered outputs | Dual-Track findings ending `<review-findings count="N" blocking="M"/>` |

## 6-Step Flywheel

1. **Developer Persona Lens & Contract**:
   - Load local preference baselines in order (skip absent files cleanly): `~/.imo/runtime/learning/developer-persona-lens.md`, `~/.imo/runtime/learning/user-profile.json`, `learn-from-history`, optional `eva-cc recall`, and current thread red-lines.
   - Synthesize 3–5 task-relevant bullets modeling quality bar & red-lines (labeled **source says**, **we infer**, or **not checked**). Lock a Stage Spec with falsifiable pre-clamp **`Done_When`** gates and monotonic **`Owner_Focus`** red-lines.
2. **Budgeted Fresh Producer**:
   - Pass only Stage Spec, allowed files, and check command (never full chat history). Split by clean modality boundaries; prefer analytical checks over trial loops.
3. **Deterministic Precheck Sniffer**:
   ```bash
   python3 <skill-dir>/scripts/precheck_sniffer.py --repo <repo> [--base <git-ref>] [--report <validation-json>] --json
   ```
   Hand its clues to the Blind Reviewer to catch post-clamp tautologies, silent swallows, test bypasses, and preview degradation.
4. **Dual-Track Blind Adversarial Review**:
   For UI/visual/media work, pair a **Code & Invariant Auditor** with a **Consumer/UX Director** inspecting rendered outputs. Both tracks are mandatory:
   - **Track 1 (Closed Contract)**: verify `Done_When` and `Owner_Focus` against raw metrics, diffs, and real consumer outputs.
   - **Track 2 (Developer-Empathy Self-Interrogation)**: put on the Persona Lens and probe 5 axes: (1) first-principles/domain fidelity, (2) continuity/ergonomics/feel, (3) boundary/state/volume conservation, (4) consumer-reality parity, (5) sibling-code analogy.
   - Tag `P0` (broken/cheated), `P1` (clear quality/spec/UX gap), `P2` (polish). End with `<review-findings count="N" blocking="M"/>` (`M = P0 + P1`).
5. **Dynamic Ratchet & Milestone Previews (`M > 0`)**:
   - Promote every Track-2 `P0`/`P1` into `Owner_Focus` (never relax prior gates). Dispatch fresh Rework Producer scoped to the `M` blockers, then fresh Blind Reviewer (max 3 rounds; escalate trade-offs if still blocked). Freeze a consumer preview after every stable pass.
6. **Final Check & Distillation (`M == 0`)**:
   - Verify the final consumer artifact yourself. Save confirmed cross-project criteria to `~/.imo/runtime/learning/developer-persona-lens.md` and compact invariants to `~/.imo/runtime/learning/user-profile.json` (sync `standard.lines`); keep project-specific facts in project docs/memory.

Read [review-protocol.md](references/review-protocol.md) for templates. Skip overhead for trivial one-file edits; never weaken `Owner_Focus` to hit `blocking == 0`.
