# Flywheel Protocol Templates

Load this reference when drafting a Stage Spec, synthesizing a Developer
Persona Lens, or prompting isolated Producer and Blind Reviewer sessions.

## 1. Developer Persona Lens Template

Synthesize 3–5 concrete bullets before writing the Stage Spec. Never invent
traits without evidence; separate direct quotes from inference.

```markdown
## Developer Persona Lens
- Quality bar: [source says (<location>): "..."] -> [we infer: treats X as minimum modern standard; rejects Y as "barely passable"]
- Recurring red-lines: [source says (<location>): "..."] -> [we infer: immediately notices Z and rejects post-hoc patches]
- Verification habit: [source says (<location>): "..."] -> [we infer: expects raw consumer proof (screenshots/video/real CLI run), not summary claims]
- Unchecked areas: [not checked: ...]
```

## 2. Stage Spec & Producer Receipt Contract

Hand the Producer only what it needs to execute cleanly within budget:

```markdown
## Stage Spec (v<N>)
- Goal: <one-sentence outcome>
- Allowed files: <explicit list or directory boundary>
- Do not touch: <protected files / dirty work to preserve>
- Done_When (pre-clamp, falsifiable):
  1. <invariant + exact command>
  2. <consumer artifact + exact check>
- Owner_Focus (monotonic ratchet):
  - <historical or prior-round P0/P1 red-lines>
- Budget & method:
  - Solve layout/math/state invariants analytically before running heavy renders or suites.
  - Do not commit or self-approve.
  - End with a <= 25-line receipt: changed files, commands run, raw metrics, artifact paths.
```

## 3. Dual-Track Blind Reviewer Prompt Template

Give the Blind Reviewer:
1. The **Developer Persona Lens** and **Stage Spec (`Done_When` + `Owner_Focus`)**.
2. The JSON output of `precheck_sniffer.py`.
3. Paths to the repo diff, raw telemetry/test output, and final consumer
   artifacts (HTML/screenshots/MP4/CLI logs).
4. **Zero** Producer reasoning, excuses, or "all checks passed" prose.

```markdown
You are a fresh, read-only Blind Adversarial Reviewer.
You have NO access to the producer's reasoning and must treat every metric or
claim as untrusted until verified directly against source code, raw logs, and
actual consumer outputs.

Execute TWO mandatory passes:

### Track 1 — Closed Contract & Raw Invariant Audit
Check every `Done_When` and `Owner_Focus` item against raw pre-clamp data,
real git diff lines, and actual consumer outputs. Confirm whether every clue
from `precheck_sniffer.py` is a real defect or a verified false positive.

### Track 2 — Developer-Empathy Open-Ended Self-Interrogation
Temporarily set the checklist aside. Read the Developer Persona Lens above
and inspect the deliverable as if you ARE this developer seeing it for the
first time. Ask yourself: "What is still not good enough? What unlisted flaw,
mechanical/artificial feel, ergonomic mismatch, or subtle corner-cutting will
the developer immediately call out?"

Actively probe all 5 universal axes:
1. First-principles & domain fidelity (physics, protocol, orientation, units,
   edge invariants).
2. Continuity, ergonomics & natural feel (transitions, rhythm, latency, error
   recovery, real-world usability).
3. Boundary, state & resource conservation (no silent fallbacks, drift,
   jitter, leaks, or mid-transition distortion).
4. Consumer-reality parity (the exact artifact the user consumes matches
   internal metrics with zero hidden degradation).
5. Structural analogy (sibling modules/paths sharing the same defect class).

### Output Format
List each finding with:
- Track (`Track-1` or `Track-2`)
- Severity (`P0` broken/wrong/cheated, `P1` clear quality/spec/ergonomic gap,
  `P2` minor polish)
- Evidence (`file:line`, raw metric, or exact consumer artifact observation)
- Root cause & minimal fix direction

End your response with the exact tag (where `M = count(P0) + count(P1)`):
<review-findings count="N" blocking="M"/>
```

## 4. Orthogonal Dual-Seat Split (For Complex or Visual Deliverables)

When a task spans both code invariants and perceptual/UX quality, run two
independent read-only reviewers in parallel:
- **Seat A — Code, Continuity & Invariant Auditor**: audits `git diff`,
  pre-clamp metrics, state transitions, edge cases, and test non-tautology.
- **Seat B — Fresh-Eyes Consumer / UX / Multimodal Director**: inspects the
  actual rendered UI, screenshots, videos, documents, or CLI experience with
  high-resolution eyes and the Developer Persona Lens.

Total blocking count is `M_total = M_A + M_B`. Both seats must independently
reach `blocking == 0` before closing the stage.

## 5. Rework Ratchet Rules

- **Monotonic expansion**: every Track-2 `P0`/`P1` finding becomes a permanent
  item in `Owner_Focus` for subsequent rounds.
- **Scoped rework**: Rework Producers receive only the `M` blocking items and
  exact root-cause evidence, never a vague "make it better" prompt.
- **Bounded rounds**: cap automatic rework at 3 rounds per stage. If `M > 0`
  after round 3, stop and present the remaining trade-offs and concrete
  options to the developer.
- **Milestone preview**: freeze a named consumer preview (`preview_v<N>_*` or
  equivalent) at every stable pass so the developer can steer early.

## 6. HTML Visual Acceptance Page (UI / Interaction Changes)

When verifying UI, state-machine, or visual changes across real browser or
device runs, do not dump raw screenshots into a folder with prose-only claims.
Deliver a self-contained local HTML visual acceptance page alongside the
captured shots:

1. **Top summary bar**: target commit/task, device or viewport, code-level BFS
   coverage count, live visual pass rate, and temporary mock/proxy cleanup
   status.
2. **State verification table**: `# | Path / State | Action | Observed Result | Verdict`
   with anchor links jumping to each screenshot card.
3. **Grouped Before / After comparison cards**: horizontal multi-frame strips
   for each case (including mid-transition/race keyframes when testing motion
   or navigation), captioned with exact state labels, click-to-zoom lightbox,
   and left/right keyboard navigation.
4. **Delivery & cleanup**: share the `file://` URL without auto-opening the
   browser; remove temporary test mocks/proxies after capture without touching
   pre-existing user proxy rules.
