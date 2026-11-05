# IMO Architecture

IMO has three durable layers:

1. `product/`: canonical commands, rules, and on-demand skills.
2. `runtime/`: versioned contracts, schemas, and shared helpers.
3. `learning/`: reviewed user-adaptation policy and data contracts.

Global `~/.imo/runtime/` contains user-level state. Project-scoped profiles,
learning state, observability events, and caches live under
`~/.imo/projects/<project-id>/runtime/`, outside application repositories.

## Source and projection

- `.imo/` in the IMO source checkout is canonical.
- Root `imo`, `scripts/`, and `skills/` are source-checkout compatibility
  surfaces only; they are not copied into consumer projects.
- `imo global install --apply` registers a bounded Codex hook and projects
  enabled skills into `~/.codex/skills/` as symlinks to canonical source.
- External plugins, skills, and runtimes stay direct-use providers by default;
  discovery is read-only and invocation is opt-in.

## Context path

`imo codex context` emits a compact advisory router. It reads cached project
and user profiles, never scans the repository or refreshes state
at prompt time, and stays within mode budgets. Detailed contracts and skills
are loaded on demand through `KNOWLEDGE.md` and skill entrypoints.

## Safety path

`imo init` and `update` write project registration only under `~/.imo/projects/`.
They write no framework files into a consumer repository. `imo uninstall`
retains a compatibility cleanup path for old managed direct-run profiles and
never removes global or project runtime knowledge by default.
