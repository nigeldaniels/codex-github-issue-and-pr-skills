# Codex GitHub Workflows

Use Codex to draft or file a GitHub issue, then let GitHub link the pull request
that resolves it. The two tools work independently. The issue number in the
branch name connects them.

| Tool | Where it runs | What it does |
| --- | --- | --- |
| [`$github-issue`](skills/github-issue/SKILL.md) | In your local Codex session | Drafts an issue in chat or files it with GitHub CLI and returns the URL. |
| [Link pull request to issue](.github/workflows/link-issue.yml) | In GitHub Actions in each repository where you install it | Adds a native closing link for a same-repository PR from an issue branch. It leaves the PR description intact. |

## Example from issue to merge

1. In the checkout where you want to file an issue, ask Codex to
   `$github-issue draft a bug report for uploads that time out after 30 seconds.`
2. Review the draft. To publish it, ask
   `$github-issue file that draft in example/client with the bug label.`
   Suppose GitHub returns issue **#42**.
3. Create a branch in that repository with `git switch -c issue-42-upload-timeout`.
   Make the fix, push the branch, and open a PR against the default branch.
4. Wait for **Link pull request to issue** to finish. Check the **Development**
   section of issue #42 for your PR before merging.
5. Merge the PR into the default branch. GitHub closes the linked issue when
   [automatic issue closure](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/managing-repository-settings/managing-auto-closing-issues)
   is enabled.

The skill stops after drafting or filing. You choose when to create a branch,
open a PR, and merge. The workflow can also link issues filed outside Codex.

## Install the Codex skill

You need Codex, a POSIX shell, and the [GitHub CLI](https://cli.github.com/).
Run `gh auth status` to check the active account. Use `gh auth login` if needed.
Clone this private repository with an account that has access.

```sh
gh repo clone nigeldaniels/codex-github-workflows
cd codex-github-workflows
```

For a first installation, run these commands from the clone's root. They copy
the skill to the path used in its example and leave an existing copy alone.

```sh
skills_dir="${CODEX_HOME:-$HOME/.codex}/skills"
mkdir -p "$skills_dir"
if [ ! -e "$skills_dir/github-issue" ] && [ ! -L "$skills_dir/github-issue" ]; then
  cp -R skills/github-issue "$skills_dir/"
fi
```

If your Codex installation discovers user skills in
[`~/.agents/skills`](https://developers.openai.com/codex/skills/) and the skill
is missing, link the copy there. Skip this step if `$github-issue` already appears.

```sh
mkdir -p "$HOME/.agents/skills"
link="$HOME/.agents/skills/github-issue"
if [ ! -e "$link" ] && [ ! -L "$link" ]; then
  ln -s "${CODEX_HOME:-$HOME/.codex}/skills/github-issue" "$link"
fi
```

The skill uses the repository you name or resolves it from the current checkout.
If the target is ambiguous, it asks. A draft stays in chat. A filing request
runs the [shell helper](skills/github-issue/scripts/create-issue.sh) once, passing
the Markdown on standard input to [`gh issue create`](https://cli.github.com/manual/gh_issue_create).
You can request labels and assignees. If a request times out, check the target
repository for the issue before retrying to avoid a duplicate.

## Install the PR workflow

Enable GitHub Actions and Issues in the target repository. Copy both files
below into that repository at the same relative paths, review them, and merge
them into its default branch. Installing the local skill alone has no effect on
a repository's Actions workflows.

| File | Purpose |
| --- | --- |
| [`.github/workflows/link-issue.yml`](.github/workflows/link-issue.yml) | Selects PR events, sets token permissions, and runs the trusted script. |
| [`scripts/link_issue.py`](scripts/link_issue.py) | Reads the event, validates the PR and issue, and adds or reuses the closing link. |

The job uses a GitHub-hosted Ubuntu runner, Python 3.10 or newer, GitHub CLI,
and the built-in `GITHUB_TOKEN`. Its permissions are read access to contents and
write access to issues and pull requests. The Python script uses the standard
library. The packages in `requirements-test.txt` are only for local tests.

### Branch names and scope

| Source branch or PR | Result |
| --- | --- |
| `issue-42`, `issue-42-upload-timeout`, `issue/42`, `issue/42-upload-timeout` | Looks up issue #42 in the PR's repository. |
| `feature/42`, `issue-042`, `issue-42abc`, `issue/42/more` | Skips the PR. The prefix must be lowercase, followed by a positive number and an optional hyphenated description without slashes. |
| Fork or PR targeting a non-default branch | Skips the PR. Retargeting a same-repository PR to the default branch triggers another check. |
| The issue already has a closing link to this PR | Keeps the link without writing again. |

For a fork, a different naming convention, or additional issues, put a
[closing reference](https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/linking-a-pull-request-to-an-issue)
such as `Closes #42` in the PR description when targeting the default branch.
The hook does not infer issue numbers from the PR title, commit messages, or
conversation history.

### What the hook verifies

On `opened`, `reopened`, and `edited` events, the workflow groups runs by PR
number. The [`pull_request_target` event](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#pull_request_target)
lets the job run the script from the default-branch commit. Keep this checkout
pinned to `github.sha` because the job has write permissions.

The script makes one GraphQL lookup to recheck the open PR, source repository,
branch names, issue identity, and existing links. It skips stale events. If a
link is needed, it makes one more call to
[`addCloseIssueReferences`](https://docs.github.com/en/graphql/reference/issues#addcloseissuereferences)
and verifies that GitHub returned the requested issue with the expected PR.
Each GitHub CLI call has a 30-second timeout. The job has a two-minute limit.

### Troubleshooting

- **No run or skipped job** — Check the source repository, branch spelling,
  target branch, and workflow installation. For a PR opened before installation,
  editing its description triggers a check.
- **Failed job** — Check the Actions log, token permissions, and issue number.
  A PR number cannot stand in for an issue. If GitHub did not confirm the link,
  inspect the issue's Development section before rerunning the job.
- **Issue still open after merge** — Check whether the link existed before the
  merge, the PR reached the default branch, and automatic closure was enabled.
  The workflow does not block merges or close issues retroactively.

## Run the tests

Use Python 3.10 or newer and a POSIX shell from this repository's root.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-test.txt
.venv/bin/python -m pytest -q
```

The [tests](tests/) use a fake GitHub CLI and simulated API responses. They
check Markdown and argument handling, branch matching, stale events, existing
links, API errors, and the workflow's checkout and permissions. Running them
does not create issues, modify PRs, or require a GitHub token.
