# Codex GitHub Issue and PR Skills

Two user-level Codex skills handle issue filing and issue-based pull requests
in any checkout. Install them once on the machine where Codex runs. Target
repositories need no workflow files, Git hooks, tokens in Secrets, or changes
to their source tree.

| Skill | What happens |
| --- | --- |
| [`$github-issue`](skills/github-issue/SKILL.md) | Codex drafts an issue in chat or submits it through GitHub CLI and returns the URL. |
| [`$github-pr`](skills/github-pr/SKILL.md) | Codex includes each source issue in the PR description when creating the PR, then verifies the closing links. |

## From issue to merge

1. Ask Codex to `Draft an issue about uploads timing out after 30 seconds.`
2. Review the draft and ask `File it in example/client with the bug label.`
   Suppose the resulting issue is #42.
3. Work on the fix on any branch, for example `feature/upload-timeout`.
   When ready, ask `Open a PR for the fix to issue #42.`
4. Codex prepares the description with a standalone `Closes #42` line. It
   submits the PR once and checks GitHub's list of closing references for the
   exact issue. It reports the URL and whether the link was verified.
5. When the PR merges into the default branch, GitHub applies its built-in
   [issue closure setting](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/managing-repository-settings/managing-auto-closing-issues).

The user-level rule below tells Codex to use the PR skill without needing to
name it on each request. The issue can come from the conversation, an explicit
issue URL, or a clear branch name such as `issue-42-retry` or `issue/42`.
Ordinary PRs without a source issue stay on the usual path. PRs opened
independently of Codex are outside the scope of these skills.

## Install once per Codex user

You need Git, a POSIX shell, [GitHub CLI](https://cli.github.com/) authenticated
for the target repositories, and Python 3.10 or newer with `docopt-ng`. Check
the account with `gh auth status`. Use `gh auth login` if needed.

```sh
gh repo clone nigeldaniels/codex-github-issue-and-pr-skills
cd codex-github-issue-and-pr-skills
/usr/bin/python3 -c 'import docopt'
```

If the import fails, install `docopt-ng>=0.9,<1` in an appropriate Python
environment and use that interpreter in the PR skill's example. The issue
skill only requires the shell and GitHub CLI.

For a first installation, run this from the clone's root. It leaves existing
skill directories alone. To update a previous installation, compare the local
copies before replacing them.

```sh
skills_dir="${CODEX_HOME:-$HOME/.codex}/skills"
mkdir -p "$skills_dir"
for name in github-issue github-pr; do
  if [ ! -e "$skills_dir/$name" ] && [ ! -L "$skills_dir/$name" ]; then
    cp -R "skills/$name" "$skills_dir/"
  fi
done
```

Add the following section once to the user-level
[`AGENTS.md`](https://developers.openai.com/codex/guides/agents-md/) in your
Codex home, normally `~/.codex/AGENTS.md`. Adjust the path for custom Codex
homes. Preserve existing instructions. Start a fresh Codex session.

```markdown
## GitHub issues and pull requests

Use `$github-issue` to draft or file GitHub issues. Whenever opening a PR that
resolves an issue, use `$github-pr` from `~/.codex/skills/github-pr/SKILL.md`.
Carry the issue from the task across branches and worktrees. Include a closing
reference in the PR body at creation and verify the closing link before
reporting success. Respect requests to leave an issue open. Do not add
workflows or hooks to the target repository for this.
```

If the skills are missing from the selector on a client that discovers user
skills in [`~/.agents/skills`](https://developers.openai.com/codex/skills/),
link the two installed skill folders there. Avoid duplicate copies.

## How the helpers work

The [issue helper](skills/github-issue/scripts/create-issue.sh) passes the
Markdown to [`gh issue create`](https://cli.github.com/manual/gh_issue_create)
on standard input. A draft stays in chat. When filing, Codex uses the named
repository or resolves it from the checkout and asks if the target is unclear.

The [PR helper](skills/github-pr/scripts/create_pr.py) takes the target
repository, pushed source branch, title and one or more issue numbers. The
following example creates a real PR when run with valid arguments.

```sh
/usr/bin/python3 "${CODEX_HOME:-$HOME/.codex}/skills/github-pr/scripts/create_pr.py" \
  --repo=example/client --head=feature/upload-timeout --issue=42 \
  --title='Retry interrupted uploads' <<'PR_BODY'
Retry transient timeouts and preserve the current upload offset.

Tested with a forced timeout and a successful retry.
PR_BODY
```

- Repeat `--issue` for each fully resolved issue. The helper deduplicates
  numbers and checks up to ten issues in the target repository before writing.
  Pass `--draft` to open a draft PR.
- It resolves the default branch, validates any explicit `--base`, and calls
  [`gh pr create`](https://cli.github.com/manual/gh_pr_create) once. The
  closing lines precede the supplied Markdown so code fences cannot hide them.
- A read-only GraphQL query checks the PR base and closing issue IDs. Each
  CLI call times out after 30 seconds. There is no automatic write retry.
- The helper stops if a requested base differs from the default branch.
  Codex can still open a PR to the requested branch with an ordinary issue
  reference and explain why it will not close automatically. For cross-repository
  issues, use the [qualified closing syntax](https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/linking-a-pull-request-to-an-issue)
  in the PR description.

## Troubleshooting

If submission times out, look for an existing issue or PR before retrying.
If a PR was created but the link could not be verified, the helper prints the
PR URL and exits with status 2. Inspect the existing PR's description and
Development section before merging. Keep the closing line when editing the PR.

Earlier versions used a GitHub Actions workflow. This version handles the
link at creation in Codex. No repository installation step is required.

## Tests

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-test.txt
.venv/bin/python -m pytest -q
```

The [tests](tests/) use a fake GitHub CLI or mock the subprocess boundary.
They cover Markdown, argument handling, issue identity, default branches,
duplicate prevention, timeouts and verification without sending writes.
