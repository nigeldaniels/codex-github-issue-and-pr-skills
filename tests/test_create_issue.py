import subprocess
from pathlib import Path

import pytest

HELPER = (
    Path(__file__).resolve().parents[1] / "skills/github-issue/scripts/create-issue.sh"
)


@pytest.mark.parametrize("status", [0, 23])
def test_passes_markdown_and_arguments_to_gh_once(tmp_path, status):
    # A private PATH prevents accidental issue creation, even on a logged-in machine.
    gh = tmp_path / "gh"
    gh.write_text(
        "#!/bin/sh\n"
        "printf '%s\\0' \"$@\" >&2\n"
        "/bin/cat >&2\n"
        "printf '%s\\n' 'https://example.test/example/project/issues/42'\n"
        'exit "$STATUS"\n',
        encoding="utf-8",
    )
    gh.chmod(0o700)
    flags = [
        "--repo",
        "example/project",
        "--title",
        "A 'quoted' title",
        "--label",
        "bug",
    ]
    body = "## Issue\n\n`$HOME` · $(echo hello)\n\nNo trailing newline".encode()
    result = subprocess.run(
        ["/bin/sh", HELPER, *flags],
        input=body,
        env={"PATH": str(tmp_path), "STATUS": str(status)},
        capture_output=True,
        check=False,
        timeout=5,
    )

    expected = ["issue", "create", *flags, "--body-file", "-"]
    assert result.stderr == b"".join(arg.encode() + b"\0" for arg in expected) + body
    assert result.stdout == b"https://example.test/example/project/issues/42\n"
    assert result.returncode == status
