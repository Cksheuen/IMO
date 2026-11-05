# IMO Acceptance Runbook

Run from the repository root:

```bash
./imo --help
./imo budget audit --json
./imo codex context --empty --stats
./imo profile status
./imo learning profile status
./imo learning profile inspect
./imo metrics status
./imo usage --json
./imo defensive audit --json
./imo global doctor --json
python3 .imo/product/scripts/check_tracked_references.py --require-tracked --json
./imo verify
```

`imo usage` includes an `IMO commands:` section; `imo global doctor` checks main-session context reach over the last 7 days and reports low-reach warnings.

Acceptance criteria:

- root wrappers delegate to `.imo/product/**`;
- context modes stay within `compact <= 1400`, `standard <= 5900`, and `worker <= 1400` characters;
- status and audit commands do not create missing runtime state;
- global install defaults to both hosts: SessionStart hooks and skill symlinks,
  plus Codex’s `imo-worker` profile; `--host claude|codex` selects one;
- `global doctor` reports states for the selected hosts and exits nonzero when unhealthy;
- dry-run global install preflights conflicts without writes;
- project init/update write zero framework files into consumer repositories;
- legacy uninstall removes only hash-matched managed files and preserves runtime;
- provider absence does not fail IMO-native verification;
- `verify_start`, per-check start/end, and `verify_end` events are paired;
- write-path smokes use a temporary runtime and leave source `.imo/.runtime`
  unchanged.

Use `./imo global install` before `--apply`. Use `imo uninstall <target>
--dry-run` before cleaning an old direct-run profile from another repository.
