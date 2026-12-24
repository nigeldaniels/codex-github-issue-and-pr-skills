import re
from pathlib import Path

import yaml

WORKFLOW = Path(__file__).resolve().parents[1] / ".github/workflows/link-issue.yml"


def test_write_enabled_job_only_runs_the_default_branch_script():
    # BaseLoader keeps the Actions key "on" as a string under YAML 1.1.
    workflow = yaml.load(WORKFLOW.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    assert set(workflow["on"]) == {"pull_request_target"}
    job = workflow["jobs"]["link-issue"]
    assert job["permissions"] == {
        "contents": "read",
        "issues": "write",
        "pull-requests": "write",
    }
    checkout, link = job["steps"]
    assert re.fullmatch(r"actions/checkout@[0-9a-f]{40}", checkout["uses"])
    assert checkout["with"]["ref"] == "${{ github.sha }}"
    assert checkout["with"]["persist-credentials"] == "false"
    assert checkout["with"]["sparse-checkout"] == "scripts/link_issue.py"
    assert link["run"] == "python3 scripts/link_issue.py"
    assert link["env"]["GH_TOKEN"] == "${{ github.token }}"
