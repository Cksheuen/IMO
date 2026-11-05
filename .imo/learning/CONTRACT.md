# IMO User Profile Contract

The user profile is the shared user-adaptation surface for IMO-owned
capabilities. Its tracked schema is `schemas/user-profile.schema.json`;
mutable profile data remains under the global runtime root.

## User Profile

The user profile is the structured, global, hot-pluggable representation of the
user as a person. It is for interpreting what the user means: phrasing,
collaboration style, ambiguity tolerance, workflow preferences, and stable
development habits. It must not store project implementation facts, framework
standards, repo paths, credentials, or technical rules that belong in project
specs, rules, skills, or project profile.

Runtime file:

```text
~/.imo/runtime/learning/user-profile.json
```

Required profile sections:

```yaml
schema_version: 1
profile_id: user-profile-id
updated_at: timestamp
status: enabled|disabled
summary:
  short_context: bounded prompt text
preferences:
  meaning_model: []
  communication: []
  workflow: []
  tool_use: []
  review_style: []
privacy:
  scope: global
  contains_project_private: false
source_refs: []
```

Prompt-time consumers may read only enabled, valid profiles and inject bounded
summary/preferences. Render the summary, then one item per line grouped under
`meaning_model`, `communication`, `workflow`, `review_style`, and `tool_use`, in
that order. Cap each item at 220 characters (including `...` when cut), stop at
whole items, and reserve a final omission count with `imo learning profile inspect`.
The standard budget covers a representative 25-item profile and all five rule
summaries; compact keeps the summary and leading meaning-model items with omissions
marked. Missing, disabled, or invalid profiles must degrade to no profile context.

Priority order when user profile is injected:

```text
current explicit user instruction
> current project rules / specs
> current local code evidence
> project profile
> user profile
```

## User Controls

Current user-profile CLI support:

```text
imo learning profile status [--json]
imo learning profile inspect [--json]
imo learning profile update --summary <text> [options]
imo learning profile enable
imo learning profile disable
imo learning profile export [--output <path>]
imo learning profile import --input <path>
```

`profile status` and `profile inspect` read global user profile state and must
not create runtime files when the profile is absent. `profile update`,
`enable`, `disable`, and `import` write only
`~/.imo/runtime/learning/user-profile.json`. Import must reject profiles whose
privacy section is not global/public-safe. `profile export` reads the profile
and either prints JSON or writes the explicit output file.
