import json
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest

from scripts import link_issue


@pytest.mark.parametrize("branch", ["issue-42-retry-timeout", "issue/42"])
def test_creates_native_closing_link(branch):
    graphql = Mock(side_effect=[lookup(branch=branch), confirmation()])

    link_issue.link_pull_request(event(branch=branch), graphql)

    assert graphql.call_args_list == [
        call(link_issue.LOOKUP, owner="example", repo="project", issue=42, pr=51),
        call(link_issue.LINK, issueId="issue-node", pullRequestId="pr-node"),
    ]


@pytest.mark.parametrize(
    "response",
    [
        {"addCloseIssueReferences": None},
        {"addCloseIssueReferences": {"issue": None}},
        {"addCloseIssueReferences": {"issue": {"id": "issue-node"}}},
    ],
)
def test_missing_confirmation_fails(response, capsys):
    graphql = Mock(side_effect=[lookup(), response])

    with pytest.raises(ValueError, match="confirm"):
        link_issue.link_pull_request(event(), graphql)

    assert "Linked" not in capsys.readouterr().out


@pytest.mark.parametrize("changes", [{"pr_id": "pr2"}, {"issue_id": "issue2"}])
def test_wrong_link_fails_the_job(changes, tmp_path, monkeypatch, capsys):
    path = tmp_path / "event.json"
    path.write_text(json.dumps(event()), encoding="utf-8")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(path))
    responses = [cli_success(lookup()), cli_success(confirmation(**changes))]
    cli = Mock(side_effect=responses)
    monkeypatch.setattr(link_issue.subprocess, "run", cli)

    assert link_issue.main() == 1
    output = capsys.readouterr()
    assert "Linked" not in output.out
    assert "confirm" in output.err
    assert cli.call_count == 2


def test_existing_closing_link_is_reused():
    graphql = Mock(return_value=lookup(links=[{"id": "issue-node"}]))

    link_issue.link_pull_request(event(), graphql)

    assert graphql.call_count == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"branch": "feature/42-retry-timeout"},
        {"branch": "issue-42unexpected"},
        {"head_repository": {"full_name": "someone/fork"}},
        {"head_repository": None},
        {"base": "release"},
        {"base": "Master"},
    ],
)
def test_unrelated_branches_forks_and_other_bases_are_ignored(changes):
    graphql = Mock()

    link_issue.link_pull_request(event(**changes), graphql)

    graphql.assert_not_called()


@pytest.mark.parametrize(
    "changes",
    [
        {"state": "MERGED"},
        {"state": "CLOSED"},
        {"baseRefName": "release"},
        {"headRefName": "issue-43"},
        {"headRepository": None},
        {"headRepository": {"id": "fork"}},
    ],
)
def test_queued_event_rechecks_the_live_pr(changes):
    data = lookup()
    data["repository"]["pullRequest"].update(changes)
    graphql = Mock(return_value=data)

    link_issue.link_pull_request(event(), graphql)

    assert graphql.call_count == 1


@pytest.mark.parametrize("changes", [{"repository": {"id": "other"}}, {"number": 43}])
def test_redirected_issue_cannot_be_linked(changes):
    data = lookup()
    data["repository"]["issueOrPullRequest"].update(changes)
    graphql = Mock(return_value=data)

    with pytest.raises(ValueError, match="issue"):
        link_issue.link_pull_request(event(), graphql)

    assert graphql.call_count == 1


def test_unavailable_closing_links_do_not_permit_a_write():
    data = lookup()
    data["repository"]["pullRequest"]["closingIssuesReferences"] = None
    graphql = Mock(return_value=data)

    with pytest.raises(ValueError, match="closing"):
        link_issue.link_pull_request(event(), graphql)

    assert graphql.call_count == 1


@pytest.mark.parametrize("issue_type", [None, "PullRequest"])
def test_missing_issue_or_pull_request_number_cannot_be_linked(issue_type):
    graphql = Mock(return_value=lookup(issue_type=issue_type))

    with pytest.raises(ValueError, match="not an issue"):
        link_issue.link_pull_request(event(), graphql)

    assert graphql.call_count == 1


def test_github_cli_failure_surfaces_the_api_error(monkeypatch):
    def reject(*args, **kwargs):
        return SimpleNamespace(returncode=1, stderr="GraphQL: permission denied")

    monkeypatch.setattr(link_issue.subprocess, "run", reject)

    with pytest.raises(ValueError, match="permission denied"):
        link_issue.github_graphql(
            link_issue.LINK, issueId="issue-node", pullRequestId="pr-node"
        )


def test_graphql_errors_override_partial_data(monkeypatch):
    response = {"data": lookup(), "errors": [{"message": "incomplete response"}]}
    cli = Mock(return_value=SimpleNamespace(returncode=0, stdout=json.dumps(response)))
    monkeypatch.setattr(link_issue.subprocess, "run", cli)

    with pytest.raises(ValueError, match="incomplete response"):
        link_issue.link_pull_request(event(), link_issue.github_graphql)

    cli.assert_called_once()


def cli_success(data):
    return SimpleNamespace(returncode=0, stdout=json.dumps({"data": data}))


def event(branch="issue-42-retry-timeout", base="master", **options):
    repository = {"full_name": "example/project", "default_branch": "master"}
    return {
        "repository": repository,
        "pull_request": {
            "number": 51,
            "head": {"ref": branch, "repo": options.get("head_repository", repository)},
            "base": {"ref": base},
        },
    }


def lookup(branch="issue-42-retry-timeout", links=None, issue_type="Issue"):
    issue = {
        "__typename": issue_type,
        "id": "issue-node",
        "number": 42,
        "repository": {"id": "repo-node"},
    }
    return {
        "repository": {
            "id": "repo-node",
            "defaultBranchRef": {"name": "master"},
            "issueOrPullRequest": issue if issue_type else None,
            "pullRequest": {
                "id": "pr-node",
                "state": "OPEN",
                "baseRefName": "master",
                "headRepository": {"id": "repo-node"},
                "headRefName": branch,
                "closingIssuesReferences": {"nodes": links or []},
            },
        },
    }


def confirmation(pr_id="pr-node", issue_id="issue-node"):
    return {
        "addCloseIssueReferences": {
            "issue": {
                "id": issue_id,
                "closedByPullRequestsReferences": {"nodes": [{"id": pr_id}]},
            }
        }
    }
