---
name: multi-session-flywheel
description: Self-expanding multi-session delivery and blind adversarial review flywheel driven by developer-persona empathy. Use on multi-phase, complex coding, refactoring, UI/visual, or high-bar tasks to infer developer standards from context, keep main as a thin coordinator, isolate execution in budgeted fresh workers, enforce Dual-Track Blind Review ending in <review-findings count="N" blocking="M"/> until blocking=0, and snapshot milestone previews.
---

# Multi-Session Developer-Empathy Flywheel

Never build and self-certify a complex deliverable in one degrading session, nor let blind review tunnel-vision on a closed checklist while missing obvious flaws.

## Roles

- **Coordinator (main)**: Thin orchestrator — Persona Lens, Stage Spec, dispatch, ratchet blockers, previews, distill until `blocking == 0`.
- **Producer (fresh worker)**: Budgeted run — preserve dirty edits, run real checks/renders, return `<= 25`-line receipt (no self-approval).
- **Blind Reviewer (fresh read-only)**: Zero praise — audit sniffer clues, diffs, raw telemetry, rendered outputs; end `<review-findings count="N" blocking="M"/>`.

## 6-Step Flywheel

1. **Persona Lens & Stage Spec**: Load absent-safe baselines (`~/.imo/runtime/learning/developer-persona-lens.md`, `user-profile.json`, `learn-from-history`, optional `eva-cc recall`, thread red-lines). Synthesize 3–5 labeled bullets (**source says** / **we infer** / **not checked**); lock falsifiable `Done_When` and monotonic `Owner_Focus`.
2. **Fresh Producer**: Pass only Stage Spec, allowed files, and check command (never full history). Solve math/layout analytically before heavy runs.
3. **Precheck Sniffer**:
   ```bash
   python3 <skill-dir>/scripts/precheck_sniffer.py --repo <repo> [--base <git-ref>] [--report <validation-json>] --json
   ```
4. **Dual-Track Blind Review**: For UI/visual work, pair Code Auditor + Consumer/UX Director inspecting rendered outputs.
   - **Track 1 (Contract)**: verify `Done_When` & `Owner_Focus` against raw metrics, diffs, consumer outputs.
   - **Track 2 (Empathy)**: probe fidelity, ergonomics/feel, state conservation, consumer parity, sibling analogy. Tag `P0`/`P1`/`P2`; end `<review-findings count="N" blocking="M"/>` (`M = P0 + P1`).
5. **Ratchet & Previews (`M > 0`)**: Promote Track-2 `P0`/`P1` into `Owner_Focus`; scoped rework + fresh review (max 3 rounds). Snapshot consumer preview (HTML visual acceptance page for UI).
6. **Final Check & Distill (`M == 0`)**: Verify final artifact directly; distill cross-project criteria to `developer-persona-lens.md` and `user-profile.json` (`standard.lines`).

Templates & HTML visual acceptance spec: [references/review-protocol.md](references/review-protocol.md). Skip for trivial 1-file edits; never weaken `Owner_Focus`.
