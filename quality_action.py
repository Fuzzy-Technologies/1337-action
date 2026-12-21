# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Run the pinned file checks and expose only a complete set of fresh reports."""

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

if __name__ == "__main__":
    if not (sys.flags.isolated and sys.flags.no_site):
        raise SystemExit("Run this entry point with python -IS.")

    sys.path.insert(0, str(Path(__file__).resolve().parent))

from quality_html import BuildHtml
from quality_sarif import BuildSarif

TOOLS_REVISION = "f4f438b4e1a62ef89652ea4a790e5b855b421114"
TOOLS_VERSION = "0.4.164"
ACTION_VERSION = "1.0.0"


def Revision(root: Path) -> str:
    """Identify a checked-out revision without consulting a remote."""

    result = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "--verify", "HEAD"],
        capture_output=True, text=True, check=False,
    )

    return result.stdout.strip() if result.returncode == 0 else ""


def VerifyTools(tools: Path, version: str) -> None:
    """Require the reviewed source snapshot and its declared patch version."""

    if version != TOOLS_VERSION or tools.is_symlink() or Revision(tools) != TOOLS_REVISION:
        raise ValueError("Unexpected repository quality tools revision.")

    with (tools / "CHANGELOG.md").open(encoding="utf-8") as changelog:
        header = changelog.read(4096)

    if f"### Patch 164 — v{version} —" not in header:
        raise ValueError("Repository quality tools version mismatch.")


def CheckProject(project: Path, tools: Path, output: Path, license_id: str) -> dict[str, Any]:
    """Separate completed checks from tool failures before reading the JSON."""

    if output.exists(follow_symlinks=False):
        raise ValueError("Expected a fresh report destination.")

    result = subprocess.run(
        [sys.executable, "-IS", str(tools / "tools/repository_quality.py"),
         "--project-root", str(project), "--output", str(output),
         f"--allow-license={license_id}"],
        cwd=tools, check=False,
    )

    if result.returncode not in (0, 1) or output.is_symlink() or not output.is_file():
        raise ValueError("The quality tools did not complete.")

    report = json.loads(output.read_text(encoding="utf-8"))

    if not isinstance(report, dict) or report.get("status") != ("pass", "fail")[result.returncode]:
        raise ValueError("The quality report and exit status disagree.")

    return report


def PrepareReports(project: Path, tools: Path, directory: Path) -> dict[str, str]:
    """Format the same checked results for users, CI and GitHub."""

    version = os.environ["QUALITY_VERSION"]
    VerifyTools(tools, version)
    report = CheckProject(project, tools, directory / "1337-quality.json", os.environ["ALLOWED_LICENSE"])
    sarif: dict[str, Any] = BuildSarif(report, version)
    count = len(sarif["runs"][0]["results"])
    revision = Revision(project) or os.environ["GITHUB_SHA"]
    html = BuildHtml(report, sarif, os.environ["GITHUB_REPOSITORY"], revision)
    sarif_path = directory / "1337-quality.sarif"
    html_path = directory / "1337-quality.html"

    if not html.lstrip().lower().startswith("<!doctype html>"):
        raise ValueError("Missing HTML document.")

    with sarif_path.open("x", encoding="utf-8") as stream:
        json.dump(sarif, stream, indent=2, allow_nan=False)
        stream.write("\n")

    with html_path.open("x", encoding="utf-8") as stream:
        stream.write(html)

    action_ref = os.environ.get("ACTION_REF") or os.environ["GITHUB_SHA"]

    if not re.fullmatch(r"[a-zA-Z0-9._/-]{1,128}", action_ref):
        action_ref = "custom ref"

    with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as summary:
        print("## 1337 Repository Quality", file=summary)
        print(f"Action {ACTION_VERSION} (`{action_ref}`) · Quality tools {version} · {count} issues\n", file=summary)
        print(f"- Python · {report['python']['checked']} files", file=summary)
        print(f"- Markdown · {report['markdown']['checked']} files", file=summary)
        print(f"- Declared license · `{report['license']['status']}`", file=summary)
        print(f"- Download `{directory.name}` and open `1337-quality.html`.", file=summary)

    return {
        "count": str(count), "name": directory.name, "directory": str(directory),
        "sarif": str(sarif_path), "html": str(html_path),
    }


def Main() -> int:
    """Publish outputs only after all three reports are ready."""

    try:
        project = Path(os.environ["GITHUB_WORKSPACE"])
        tools_name = os.environ["TOOLS"]

        if not re.fullmatch(r"\.1337-tools-[a-zA-Z0-9]{10}", tools_name):
            raise ValueError("Unexpected tools directory.")

        directory = Path(tempfile.mkdtemp(prefix="1337-quality-", dir=os.environ["RUNNER_TEMP"]))
        outputs = PrepareReports(project, project / tools_name, directory)

        with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as stream:
            for name, value in outputs.items():
                print(f"{name}={value}", file=stream)

    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        print("::error::Cannot prepare a complete quality report. Check the tool revision, "
              "tracked files, license input and runner diagnostics.", file=sys.stderr)

        return 2

    return 0


if __name__ == "__main__":
    sys.exit(Main())
