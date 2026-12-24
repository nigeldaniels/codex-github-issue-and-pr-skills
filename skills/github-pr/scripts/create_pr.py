"""Create one PR with its source issues linked for closure on merge.

Usage:
  create_pr.py --repo=REPO --head=BRANCH --title=TITLE (--issue=N)... [--base=BRANCH] [--draft]

Options:
  --repo=REPO    Target OWNER/REPO on GitHub.
  --head=BRANCH  Already pushed source branch, optionally USER:BRANCH.
  --title=TITLE  PR title. Supply the Markdown description on stdin.
  --issue=N      Issue number in the target repository. Repeat for each fix.
  --base=BRANCH  Check the requested base against the default branch.
  --draft        Open a draft PR.
"""

import json
import re
import subprocess
import sys

from docopt import docopt

LOOKUP = """
query SourceIssue($owner: String!, $repo: String!, $number: Int!) {
  repository(owner: $owner, name: $repo) {
    nameWithOwner
    defaultBranchRef { name }
    issue(number: $number) { id number repository { nameWithOwner } }
  }
}
"""
VERIFY = """
query ClosingLinks($owner: String!, $repo: String!, $number: Int!) {
  repository(owner: $owner, name: $repo) {
    defaultBranchRef { name }
    pullRequest(number: $number) {
      baseRefName
      closingIssuesReferences(first: 10) { nodes { id } }
    }
  }
}
"""
FAILURES = (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError)


def main(argv=None) -> int:
    options = docopt(__doc__, argv=argv)
    try:
        repo = options["--repo"]
        numbers = issue_numbers(options["--issue"])
        base, ids = validate_issues(repo, numbers, options["--base"])
        body = closing_body(sys.stdin.read(), numbers)
    except FAILURES as exc:
        print(f"PR creation stopped before submission. {exc}", file=sys.stderr)
        return 1

    # A timeout can leave a real PR behind. Never retry a write automatically.
    try:
        url = submit(options, base, body)
        print(url, flush=True)
    except FAILURES as exc:
        print(f"Check for an existing PR before retrying. {exc}", file=sys.stderr)
        return 1

    try:
        verify_links(repo, url, ids)
    except FAILURES as exc:
        print(
            f"PR created. Check its closing links before merging. {exc}",
            file=sys.stderr,
        )
        return 2
    print("Verified closing links for " + ", ".join(f"#{n}" for n in numbers))
    return 0


def issue_numbers(values: list[str]) -> list[int]:
    if not values or any(not re.fullmatch(r"[1-9][0-9]*", v) for v in values):
        raise ValueError("Supply a positive number for each issue.")
    numbers = list(dict.fromkeys(int(v) for v in values))
    if len(numbers) > 10:
        raise ValueError("GitHub supports up to ten closing links per PR.")
    return numbers


def validate_issues(
    repo: str, numbers: list[int], base: str | None
) -> tuple[str, set[str]]:
    if not re.fullmatch(r"[\w-]+/[\w.-]+", repo, re.ASCII):
        raise ValueError("Use OWNER/REPO as the target.")
    ids = set()
    for number in numbers:
        data = query(LOOKUP, repo, number)
        default = data["defaultBranchRef"]["name"]
        if base is not None and base != default:
            raise ValueError(
                f"Automatic closure requires the default branch {default}."
            )
        base = default
        issue = data["issue"]
        if (
            not issue
            or not issue["id"]
            or issue["number"] != number
            or issue["repository"]["nameWithOwner"] != data["nameWithOwner"]
            or not isinstance(data["nameWithOwner"], str)
            or data["nameWithOwner"].lower() != repo.lower()
        ):
            raise ValueError(f"Could not confirm issue #{number} in {repo}.")
        ids.add(issue["id"])
    return base, ids


def closing_body(body: str, numbers: list[int]) -> str:
    # Put the directives before user Markdown so an unclosed fence or HTML
    # comment in the description cannot hide them. Reuse a leading directive.
    existing = set()
    for line in body.splitlines():
        match = re.fullmatch(
            r"(?:close[sd]?|fix(?:es|ed)?|resolve[sd]?)\s+#([0-9]+)\s*",
            line,
            re.IGNORECASE,
        )
        if not match:
            break
        existing.add(int(match[1]))
    lines = [f"Closes #{n}" for n in numbers if n not in existing]
    if not lines:
        return body
    return "\n".join(lines) + ("\n\n" + body if body else "\n")


def submit(options: dict, base: str, body: str) -> str:
    args = [
        "pr",
        "create",
        "--repo",
        options["--repo"],
        "--base",
        base,
        "--head",
        options["--head"],
        "--title",
        options["--title"],
        "--body-file",
        "-",
    ]
    if options["--draft"]:
        args.append("--draft")
    url = gh(args, body).strip()
    if not re.fullmatch(
        rf"https://github\.com/{re.escape(options['--repo'])}/pull/[1-9][0-9]*",
        url,
        re.IGNORECASE,
    ):
        raise ValueError("GitHub CLI did not return the expected PR URL.")
    return url


def verify_links(repo: str, url: str, expected: set[str]) -> None:
    data = query(VERIFY, repo, int(url.rsplit("/", 1)[1]))
    pr = data["pullRequest"]
    if pr["baseRefName"] != data["defaultBranchRef"]["name"]:
        raise ValueError("The PR does not target the default branch.")
    linked = {node["id"] for node in pr["closingIssuesReferences"]["nodes"]}
    if not expected.issubset(linked):
        raise ValueError("GitHub has not confirmed all expected issues.")


def query(operation: str, repo: str, number: int) -> dict:
    owner, name = repo.split("/")
    variables = {"owner": owner, "repo": name, "number": number}
    payload = json.dumps({"query": operation, "variables": variables})
    response = json.loads(gh(["api", "graphql", "--input", "-"], payload))
    if not isinstance(response, dict) or response.get("errors"):
        raise ValueError("GitHub could not complete the GraphQL lookup.")
    return response["data"]["repository"]


def gh(args: list[str], stdin: str) -> str:
    result = subprocess.run(
        ["gh", *args],
        input=stdin,
        capture_output=True,
        check=False,
        encoding="utf-8",
        timeout=30,
    )
    if result.returncode:
        raise ValueError(result.stderr.strip() or "GitHub CLI failed.")
    return result.stdout


if __name__ == "__main__":
    sys.exit(main())
