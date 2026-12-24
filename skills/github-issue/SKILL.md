---
name: github-issue
description: Draft or file a GitHub issue for a bug, feature, or follow-up. Use when asked to open, create, or draft a GitHub issue.
---

# GitHub issue

Use the repo the user names. Otherwise resolve it from the working checkout
with `gh repo view --json nameWithOwner --jq .nameWithOwner`. Ask if the repo
is still ambiguous.

Use the supplied title and body when given. Otherwise write a short title and
include the impact, expected behavior, and reproduction or acceptance criteria
where they help. For a draft request, return the title and Markdown body.

When the user asks to file it, run the [helper](scripts/create-issue.sh) once
with the resolved repo and title. Pass requested labels or assignees as GitHub
CLI flags. Shell-quote argument values and use a quoted heredoc delimiter that
doesn't appear on its own line in the body.

```sh
sh "${CODEX_HOME:-$HOME/.codex}/skills/github-issue/scripts/create-issue.sh" \
  --repo 'OWNER/REPO' --title 'Issue title' <<'ISSUE_BODY'
Issue body in Markdown.
ISSUE_BODY
```

Return the issue URL from `gh`. If the result is ambiguous, check the target
repo for the issue before retrying.
