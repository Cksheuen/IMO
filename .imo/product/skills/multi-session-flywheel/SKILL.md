---
name: multi-session-flywheel
description: Self-expanding multi-session delivery and blind adversarial review flywheel driven by developer-persona empathy. Use on multi-phase, complex coding, refactoring, UI/visual, or high-bar tasks to infer the developer's standards from past critiques and context, keep main as a thin coordinator, isolate execution in budgeted fresh workers, enforce Dual-Track Blind Review (closed contract + open-ended developer-empathy self-interrogation ending in <review-findings count="N" blocking="M"/>) until blocking=0, and snapshot milestone previews.
---

# Multi-Session Developer-Empathy Flywheel

Never build and self-certify a complex deliverable in one degrading session,
and never let a blind reviewer tunnel-vision on a closed checklist while
missing obvious flaws the developer would spot immediately.

## Roles and budgets

| Role | Isolation | Responsibility | Output contract |
| --- | --- | --- | --- |
| **Coordinator** (main) | Thin orchestrator | Build Developer Persona Lens + Stage Spec, dispatch workers/reviewers, ratchet blockers, freeze milestone previews, distill lessons | Bounded spec, milestone preview, final concise report (`blocking == 0`) |
| **Producer** (fresh worker) | Fresh session, bounded budget | Preserve dirty edits, split heavy work by modality, run real checks/renders | Receipt (`<= 25` lines): files changed, commands run, raw un-clamped metrics, artifact paths. **No self-approval.** |
| **Blind Reviewer** (fresh read-only) | Fresh read-only; **zero producer reasoning or self-praise** | Audit sniffer clues, real diffs, raw telemetry, and real consumer outputs (UI, screenshots, media, CLI) | Dual-Track findings ending with `<review-findings count="N" blocking="M"/>` |

## 6-step flywheel

1. **Build the Developer Persona Lens & Contract**
   - Read available local signals (skip absent ones cleanly): active IMO user
     profile, recent corrections via `learn-from-history`, recent PR/review
     comments, optional local memory CLI, and current thread red-lines.
   - Synthesize 3–5 bullets modeling *who this developer is*: what counts as
     modern/non-amateur quality, what shortcuts or stiff/fake outputs trigger
     pushback, and what unspoken invariants they expect. Label each bullet
     **source says (location)**, **we infer**, or **not checked**.
   - Lock a Stage Spec with falsifiable pre-clamp **`Done_When`** gates and
     monotonic **`Owner_Focus`** red-lines.

2. **Dispatch a Budgeted Fresh Producer**
   - Pass only the Stage Spec, allowed files, and check command (not full chat
     history). Split across clean modality boundaries (schemas/assets vs core
     logic vs presentation/media) and prefer analytical checks over trial loops.

3. **Run the Deterministic Precheck Sniffer**
   ```bash
   python3 <skill-dir>/scripts/precheck_sniffer.py --repo <repo> [--base <git-ref>] [--report <validation-json>] --json
   ```
   Hand its clues to the Blind Reviewer to catch post-clamp tautological
   metrics, silent error swallows, test/gate bypasses, and preview media
   degradation before qualitative review begins.

4. **Run Dual-Track Blind Adversarial Review**
   For visual/UI/media work, pair a **Code & Invariant Auditor** with a
   **Fresh-Eyes Consumer/UX Director** reading actual rendered outputs. Every
   reviewer MUST run both tracks:
   - **Track 1 — Closed Contract Audit**: verify every `Done_When` and
     `Owner_Focus` item against raw pre-clamp metrics, real diffs, and real
     consumer outputs.
   - **Track 2 — Developer-Empathy Open-Ended Self-Interrogation** (mandatory):
     set the checklist aside, put on the Developer Persona Lens, and ask:
     *"Knowing how this developer thinks and critiques, what unlisted defect,
     ergonomic roughness, or 'barely passable' shortcut will they call out?"*
     Probe 5 universal axes: (1) first-principles & domain fidelity,
     (2) continuity, ergonomics & natural feel, (3) boundary, state & volume
     conservation, (4) consumer-reality parity, (5) structural analogy in
     sibling code.
   - Tag findings `P0` (broken/wrong/cheated), `P1` (clear quality/spec/UX
     gap), or `P2` (polish). End with `<review-findings count="N" blocking="M"/>`
     where `M = P0 + P1`.

5. **Dynamic Ratchet & Milestone Previews (`M > 0`)**
   - Promote every new Track-2 `P0`/`P1` finding into `Owner_Focus` (never
     relax prior gates). Dispatch a fresh Rework Producer scoped strictly to
     the `M` blockers, then re-verify with a fresh Blind Reviewer (cap at 3
     rounds; escalate trade-offs with options if still blocked).
   - Freeze a concrete consumer preview after every stable pass so the
     developer can steer early.

6. **Final Check & Memory Distillation (`M == 0`)**
   - Verify the final consumer artifact yourself. Save confirmed person-level
     preferences to the global user profile and project-specific invariants to
     project memory/docs (never mix project-private facts into global profiles).

Read [review-protocol.md](references/review-protocol.md) for templates
(Developer Persona Lens, Stage Spec, Dual-Track Reviewer prompt, Ratchet rules).

## Boundaries

- Skip multi-session overhead for trivial one-file fixes, Q&A, or small edits.
- Never weaken an existing `Owner_Focus` gate just to hit `blocking == 0`.
