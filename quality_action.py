# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Run the pinned file checks and expose only a complete set of fresh reports."""

import json
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

if __name__ == "__main__":
    if not (sys.flags.isolated and sys.flags.no_site):
        raise SystemExit("Run this entry point with python -IS.")

    sys.path.insert(0, str(Path(__file__).resolve().parent))

from quality_baseline import Baseline, Capture
from quality_html import BuildHtml
from quality_sarif import BuildSarif

REVISIONS = {
    "0.4.164": "f4f438b4e1a62ef89652ea4a790e5b855b421114",
    "0.4.166": "4663546b7a1401b96168f471e114f562db721ace",
}
ACTION_VERSION = "1.1.0"


def Revision(root: Path) -> str:
    """Identify a checked-out revision without consulting a remote."""

    result = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "--verify", "HEAD"],
        capture_output=True, text=True, check=False,
    )

    return result.stdout.strip() if result.returncode == 0 else ""


def VerifyTools(tools: Path, version: str) -> None:
    """Require the reviewed source snapshot and its declared patch version."""

    if version not in REVISIONS or tools.is_symlink() or Revision(tools) != REVISIONS[version]:
        raise ValueError("Unexpected repository quality tools revision.")

    with (tools / "CHANGELOG.md").open(encoding="utf-8") as changelog:
        header = changelog.read(4096)

    if f"### Patch {version.split('.')[-1]} — v{version} —" not in header:
        raise ValueError("Repository quality tools version mismatch.")


def CheckProject(project: Path, tools: Path, output: Path, license_id: str,
                 extra: tuple[str, ...] = ()) -> dict[str, Any]:
    """Separate completed checks from tool failures before reading the JSON."""

    if output.exists(follow_symlinks=False):
        raise ValueError("Expected a fresh report destination.")

    result = subprocess.run(
        [sys.executable, "-IS", str(tools / "tools/repository_quality.py"),
         "--project-root", str(project), "--output", str(output),
         f"--allow-license={license_id}", *extra],
        cwd=tools, check=False,
    )

    if result.returncode not in (0, 1) or output.is_symlink() or not output.is_file():
        raise ValueError("The quality tools did not complete.")

    report = json.loads(output.read_text(encoding="utf-8"))

    if not isinstance(report, dict) or report.get("status") != ("pass", "fail")[result.returncode]:
        raise ValueError("The quality report and exit status disagree.")

    return report


def _Summary(report: dict, results: list, version: str) -> str:
    """Publish counts only. Untrusted file names and code never reach job Markdown."""

    counts = Counter(result["ruleId"] for result in results)
    python_count = report["python"]["checked"]
    markdown_count = report["markdown"]["checked"]
    license_status = report["license"]["status"]
    pulse = report.get("pulse")
    ref = os.environ.get("ACTION_REF") or os.environ["GITHUB_SHA"]

    if not re.fullmatch(r"[a-zA-Z0-9._/-]{1,128}", ref):
        ref = "custom ref"

    status = "🟠 Review findings" if results else "🟢 Passed"
    noun = "finding" if len(results) == 1 else "findings"
    lines = [
        f"**{status}** · {len(results)} {noun} · {python_count} Python · {markdown_count} Markdown",
        "", "| Check | Files or policy | Findings |", "| :--- | :--- | ---: |",
        f"| Python syntax | {python_count} | {counts['python-syntax']} |",
        f"| Markdown tables | {markdown_count} | {counts['markdown-table']} |",
        f"| Project license | {license_status} | {counts['project-license']} |",
    ]

    if pulse:
        ruff_count = sum(n for rule, n in counts.items() if rule.startswith("ruff-"))
        lines.extend([
            f"| Ruff | 7 rules | {ruff_count} |",
            f"| Complexity | McCabe > {pulse['max_complexity']} | {counts['python-complexity']} |",
            f"| Duplicate functions | Python | {counts['python-duplicate']} |",
            f"| Possible secrets | {pulse['checked']} | {counts['possible-secret']} |",
        ])

    else:
        lines.extend(["", "Legacy profile. Extended checks require source version 0.4.166."])

    lines.extend(["", f"Action {ACTION_VERSION} (`{ref}`) · Quality tools {version}", ""])

    return "\n".join(lines)


def PrepareReports(project: Path, tools: Path, directory: Path) -> dict[str, str]:
    """Format the same checked results for users, CI and GitHub."""

    version = os.environ["QUALITY_VERSION"]
    VerifyTools(tools, version)
    extra: tuple[str, ...] = ()
    requested_limit: int | None = None

    if version == "0.4.166":
        raw_limit = os.environ["MAX_COMPLEXITY"]
        requested_limit = int(raw_limit)
        extra = ("--code-pulse", "--ruff", os.environ["PULSE_RUFF"],
                 "--max-complexity", raw_limit)

    before = Capture(project, version)
    report = CheckProject(project, tools, directory / "1337-quality.json",
                          os.environ["ALLOWED_LICENSE"], extra)

    if ("pulse" in report) != bool(extra):
        raise ValueError("Incomplete Code Pulse report.")

    sarif: dict[str, Any] = BuildSarif(report, ACTION_VERSION)

    if requested_limit is not None and report["pulse"]["max_complexity"] != requested_limit:
        raise ValueError("The reported complexity limit differs from max-complexity.")

    count = len(sarif["runs"][0]["results"])
    revision = Revision(project) or os.environ["GITHUB_SHA"]
    after = Capture(project, version) if before and before.revision == revision else None
    baseline = Baseline(before, after, report, sarif, REVISIONS[version], os.environ["ALLOWED_LICENSE"])
    html = BuildHtml(report, sarif, os.environ["GITHUB_REPOSITORY"], revision, baseline=baseline)
    sarif_path = directory / "1337-quality.sarif"
    html_path = directory / "1337-quality.html"

    if not html.lstrip().lower().startswith("<!doctype html>"):
        raise ValueError("Missing HTML document.")

    with sarif_path.open("x", encoding="utf-8") as stream:
        json.dump(sarif, stream, indent=2, allow_nan=False)
        stream.write("\n")

    with html_path.open("x", encoding="utf-8") as stream:
        stream.write(html)

    # Keep the original three-file artifact and the single-file preview byte-identical.
    preview = directory.with_suffix(".html")
    preview.hardlink_to(html_path)
    summary = directory.with_suffix(".md")

    with summary.open("x", encoding="utf-8") as stream:
        stream.write(_Summary(report, sarif["runs"][0]["results"], version))

    return {
        "count": str(count), "name": directory.name, "directory": str(directory),
        "sarif": str(sarif_path), "html": str(html_path), "preview": str(preview),
        "preview_name": preview.name, "summary": str(summary),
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
