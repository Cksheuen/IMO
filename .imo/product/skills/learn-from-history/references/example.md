# Learn From History Example

Input: "Review last week's sessions for project piano."
Illustrative candidates (session IDs stand for actual evidence):

| Candidate | Evidence | Scope | Certainty |
| --- | --- | --- | --- |
| We infer: preserve my dirty edits | Source says (Oct 10, s1): "Don't revert my edits"; repeated in s2 | Project piano | High |
| We infer: keep reports short | Source says (Oct 12, s3): "Just the result, please" | Project piano | Medium |
| We infer: use pnpm | Source says (Oct 13, s4): "I said pnpm"; current config not checked | Project piano | Low |

## Script Flags

```bash
python3 <skill-dir>/scripts/extract_user_messages.py --source both --since YYYY-MM-DD [--until YYYY-MM-DD] [--project <cwd-substring>] [--max-chars 400] [--with-reply] [--out <file>]
```

- `--max-chars 400` is the default; increase it if a correction is cut short.
- `--out <file>` writes JSONL for chunked reading; use a private temp file and remove it after review.
- `--with-reply` adds the preceding assistant text (`reply`), source `file`, and 0-based `index`.
- The script never edits history.
