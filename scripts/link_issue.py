"""Attach a GitHub closing reference for a pull request from an issue branch."""

import json
import os
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

ISSUE_BRANCH = re.compile(r"issue[-/]([1-9][0-9]*)(?:-[^/]+)?")
LOOKUP = """
query LookupIssue($owner: String!, $repo: String!, $issue: Int!, $pr: Int!) {
  repository(owner: $owner, name: $repo) {
    id
    defaultBranchRef { name }
    issueOrPullRequest(number: $issue) {
      __typename
      ... on Issue { id number repository { id } }
    }
    pullRequest(number: $pr) {
      id
      state
      baseRefName
      headRefName
      headRepository { id }
      closingIssuesReferences(first: 10) { nodes { id } }
    }
  }
}
"""
LINK = """
mutation LinkIssue($issueId: ID!, $pullRequestId: ID!) {
  addCloseIssueReferences(input: {
    issueId: $issueId, pullRequestIds: [$pullRequestId]
  }) {
    issue {
      id
      closedByPullRequestsReferences(first: 10) { nodes { id } }
    }
  }
}
"""


def main() -> int:
    try:
        path = Path(os.environ["GITHUB_EVENT_PATH"])
        event = json.loads(path.read_text(encoding="utf-8"))
        link_pull_request(event, github_graphql)
    except (
        KeyError,
        OSError,
        TypeError,
        ValueError,
        subprocess.SubprocessError,
    ) as exc:
        print(f"Could not link the pull request to its issue ({exc}).", file=sys.stderr)
        return 1
    return 0


def link_pull_request(event: dict, graphql: Callable[..., dict]) -> None:
    repository = event["repository"]
    pull_request = event["pull_request"]
    branch = pull_request["head"]["ref"]
    match = ISSUE_BRANCH.fullmatch(branch)
    head_repository = pull_request["head"]["repo"]
    if (
        match is None
        or not head_repository
        or head_repository["full_name"] != repository["full_name"]
        or pull_request["base"]["ref"] != repository["default_branch"]
    ):
        return

    owner, repo = repository["full_name"].split("/", maxsplit=1)
    issue_number = int(match[1])
    pull_request_number = pull_request["number"]
    data = graphql(
        LOOKUP, owner=owner, repo=repo, issue=issue_number, pr=pull_request_number
    )["repository"]
    if not data or not data["defaultBranchRef"]:
        raise ValueError("GitHub did not return the repository and its default branch")
    current = data["pullRequest"]
    # A queued run may outlive the PR or a change to its repository or refs.
    if (
        not current
        or current["state"] != "OPEN"
        or not current["headRepository"]
        or current["headRepository"]["id"] != data["id"]
        or current["baseRefName"] != data["defaultBranchRef"]["name"]
        or current["baseRefName"] != pull_request["base"]["ref"]
        or current["headRefName"] != branch
    ):
        return

    issue = data["issueOrPullRequest"]
    if not issue or issue["__typename"] != "Issue":
        raise ValueError(f"#{issue_number} is not an issue in {owner}/{repo}")
    if issue["repository"]["id"] != data["id"] or issue["number"] != issue_number:
        raise ValueError(f"GitHub resolved #{issue_number} to a different issue")
    if has_reference(current["closingIssuesReferences"], issue["id"]):
        return

    add_closing_link(graphql, issue["id"], current["id"])
    print(f"Linked PR #{pull_request_number} to close issue #{issue_number} on merge.")


def add_closing_link(graphql: Callable[..., dict], issue_id: str, pr_id: str) -> None:
    # Confirm both sides in the mutation response, without a third API call.
    result = graphql(LINK, issueId=issue_id, pullRequestId=pr_id)
    payload = result.get("addCloseIssueReferences")
    issue = payload.get("issue") if isinstance(payload, dict) else None
    if (
        not isinstance(issue, dict)
        or issue.get("id") != issue_id
        or not has_reference(issue.get("closedByPullRequestsReferences"), pr_id)
    ):
        raise ValueError("GitHub did not confirm the requested closing link")


def has_reference(connection: dict | None, target_id: str) -> bool:
    # GitHub limits links to ten in either direction. A null connection means
    # unknown state, so treating it as an empty list could trigger another write.
    nodes = connection.get("nodes") if isinstance(connection, dict) else None
    if not isinstance(nodes, list) or any(
        not isinstance(node, dict) or not node.get("id") for node in nodes
    ):
        raise ValueError("GitHub did not confirm the closing references")
    return any(node["id"] == target_id for node in nodes)


def github_graphql(query: str, **variables: str | int) -> dict:
    result = subprocess.run(
        ["gh", "api", "graphql", "--input", "-"],
        input=json.dumps({"query": query, "variables": variables}),
        capture_output=True,
        check=False,
        text=True,
        timeout=30,
    )
    if result.returncode:
        raise ValueError(result.stderr.strip() or "GitHub CLI request failed")
    response = json.loads(result.stdout)
    if not isinstance(response, dict):
        raise TypeError("Invalid GraphQL response from GitHub")
    if response.get("errors"):
        raise ValueError(response["errors"][0]["message"])
    if not isinstance(response.get("data"), dict):
        raise TypeError("GitHub returned no GraphQL data")
    return response["data"]


if __name__ == "__main__":
    sys.exit(main())
