import io
import json
from subprocess import TimeoutExpired
from types import SimpleNamespace
from unittest.mock import Mock

import create_pr
import pytest

ARGS = [
    "--repo=example/client",
    "--head=feature/upload",
    "--title=Fix upload",
    "--issue=42",
]
URL = "https://github.com/example/client/pull/85"


def lookup(number=42):
    return repository(
        issue={
            "id": f"I{number}",
            "number": number,
            "repository": {"nameWithOwner": "example/client"},
        }
    )


def links(*ids, base="master"):
    nodes = [{"id": value} for value in ids or ("I42",)]
    return repository(
        pullRequest={"baseRefName": base, "closingIssuesReferences": {"nodes": nodes}}
    )


def repository(**fields):
    data = {
        "nameWithOwner": "example/client",
        "defaultBranchRef": {"name": "master"},
        **fields,
    }
    return success(json.dumps({"data": {"repository": data}}))


def success(output):
    return SimpleNamespace(returncode=0, stdout=output, stderr="")


def test_opens_once_with_issue_from_task_on_arbitrary_branch(monkeypatch, capsys):
    cli = setup_cli(monkeypatch, lookup(), success(URL), links())
    assert create_pr.main([*ARGS, "--draft"]) == 0
    assert cli.call_count == 3
    first, create, verify = cli.call_args_list
    assert json.loads(first.kwargs["input"])["variables"]["number"] == 42
    assert create.args[0] == [
        "gh",
        "pr",
        "create",
        "--repo",
        "example/client",
        "--base",
        "master",
        "--head",
        "feature/upload",
        "--title",
        "Fix upload",
        "--body-file",
        "-",
        "--draft",
    ]
    assert create.kwargs["input"] == "Closes #42\n\n## Fix\n\n$HOME · ```"
    assert json.loads(verify.kwargs["input"])["variables"]["number"] == 85
    assert URL in capsys.readouterr().out


def test_multiple_issues_and_existing_directive(monkeypatch):
    cli = setup_cli(
        monkeypatch, lookup(), lookup(43), success(URL), links("I42", "I43")
    )
    monkeypatch.setattr(create_pr.sys, "stdin", io.StringIO("Fixes #42\n\nDetails"))
    assert create_pr.main([*ARGS, "--issue=43", "--issue=42"]) == 0
    assert cli.call_args_list[2].kwargs["input"] == "Closes #43\n\nFixes #42\n\nDetails"


@pytest.mark.parametrize(
    "issue",
    [
        None,
        {
            "id": "I42",
            "number": 42,
            "repository": {"nameWithOwner": "elsewhere/client"},
        },
    ],
)
def test_missing_or_redirected_issue_stops_before_write(monkeypatch, issue):
    cli = setup_cli(monkeypatch, repository(issue=issue))
    assert create_pr.main(ARGS) == 1
    cli.assert_called_once()


def test_no_change_to_requested_base(monkeypatch):
    cli = setup_cli(monkeypatch, lookup())
    assert create_pr.main([*ARGS, "--base=release"]) == 1
    cli.assert_called_once()


@pytest.mark.parametrize("number", ["0", "-1", "42/other", "1; echo x"])
def test_invalid_numbers_never_reach_gh(monkeypatch, number):
    cli = setup_cli(monkeypatch)
    assert create_pr.main([*ARGS[:-1], "--issue=" + number]) == 1
    cli.assert_not_called()


@pytest.mark.parametrize(
    "response",
    [
        links("unrelated"),
        links("I42", base="other"),
        success("null"),
        success('{"errors":[{"message":"unavailable"}]}'),
        TimeoutExpired("gh", 30),
    ],
)
def test_keeps_url_when_verification_fails(monkeypatch, capsys, response):
    cli = setup_cli(monkeypatch, lookup(), success(URL), response)
    assert create_pr.main(ARGS) == 2
    assert cli.call_count == 3
    output = capsys.readouterr()
    assert URL in output.out
    assert "PR created" in output.err


def test_timeout_does_not_retry_submission(monkeypatch, capsys):
    cli = setup_cli(monkeypatch, lookup(), TimeoutExpired("gh", 30))
    assert create_pr.main(ARGS) == 1
    assert cli.call_count == 2
    assert "before retrying" in capsys.readouterr().err


def setup_cli(monkeypatch, *results):
    run = Mock(side_effect=results)
    monkeypatch.setattr(create_pr.subprocess, "run", run)
    monkeypatch.setattr(create_pr.sys, "stdin", io.StringIO("## Fix\n\n$HOME · ```"))
    return run


def test_no_duplicate_when_given_existing_closing_line():
    assert (
        create_pr.closing_body("Closes #42\n\nDetails", [42]) == "Closes #42\n\nDetails"
    )


def test_more_than_ten_issues_rejected_without_requests(monkeypatch):
    cli = setup_cli(monkeypatch)
    assert create_pr.main([*ARGS, *[f"--issue={n}" for n in range(1, 11)]]) == 1
    cli.assert_not_called()


def test_wrong_pr_repo_never_verified(monkeypatch):
    cli = setup_cli(
        monkeypatch, lookup(), success("https://github.com/another/client/pull/85")
    )
    assert create_pr.main(ARGS) == 1
    assert cli.call_count == 2
