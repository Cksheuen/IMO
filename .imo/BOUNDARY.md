# IMO Boundaries

## Ownership

- Canonical product source: `.imo/product/**`.
- Stable runtime contracts: `.imo/runtime/**`.
- User-profile contract and schema: `.imo/learning/**`.
- Local mutable state: `~/.imo/runtime/**` and project namespaces under
  `~/.imo/projects/<project-id>/runtime/**`.
- Root wrappers and projections contain no competing implementation.
- External providers, host configuration, and repository task workflows remain
  independently owned.

## Integration

- Provider discovery is read-only.
- Provider invocation is disabled by default and requires explicit ownership,
  side-effect, and safe-mode metadata.
- Provider failures degrade at the integration boundary and must not break IMO
  native commands.
- Codex integration owns only its exact hook registration and declared skill
  symlinks; installation records prior projections so uninstall can restore them.

## User profile

- Global profiles contain person-level preferences, not secrets or project-private facts.
- Profile updates and imports are explicit; prompt-time reads use enabled, valid profiles only.

## Runtime and verification

- Prompt-time context reads cached state only.
- Read-only commands treat missing runtime state as empty or missing.
- Tests that write runtime state must back it up and restore it.
- Durable behavioral guardrails should be schemas, metadata, or executable
  checks rather than prose alone.
