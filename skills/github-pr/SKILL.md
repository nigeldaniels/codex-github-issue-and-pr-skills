---
name: github-pr
description: Open a GitHub pull request from an issue, include closing references at creation and verify them. Use when a PR resolves an issue identified in the task or branch.
---

# Open a pull request from an issue

Carry the source issue from the user's request or the issue being implemented,
even when the branch has a different name. An unambiguous same-repository
`issue-42-description` or `issue/42` branch can also identify the source.
Confirm the repository. Resolve conflicts before linking. Never infer a fix
from an unrelated number or a passing mention. Respect an explicit request
to leave an issue open.

For an authorized PR from an already pushed branch, run the
[helper](scripts/create_pr.py) once from the checkout. Use the actual source
branch and target repository. Supply plain Markdown on stdin. The helper
adds the closing lines. Repeat `--issue` for each issue fully resolved. Pass
`--draft` for a draft PR and `--base` if the user specified a base.

```sh
/usr/bin/python3 "${CODEX_HOME:-$HOME/.codex}/skills/github-pr/scripts/create_pr.py" \
  --repo=OWNER/REPO --head=feature/upload --title='Fix upload timeout' --issue=42 <<'PR_BODY'
## Summary
Explain the change and tests here.
PR_BODY
```

The helper checks issue identity and targets the default branch. Return the URL
and verified issues. If the PR exists but verification fails, inspect the
existing PR and report any missing link. Never rerun creation to fix a link.

For a different repository's issue, use `Closes OWNER/REPO#42` in the authorized
PR body and verify the exact repository and number. For a non-default base,
honor the requested base and explain the automatic closure limitation. Use
the ordinary PR flow for unrelated changes. Preserve closing references when
editing a PR unless the user asks to remove them.
