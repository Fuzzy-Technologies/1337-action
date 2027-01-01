# SPDX-FileCopyrightText: 2027 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Generate Code Pulse reports from invented metadata without running checks."""

import argparse
import hashlib
import json
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import quality_action

REPOSITORY = "demo/synthetic-review"
REVISION = "0123456789abcdef" * 2 + "01234567"
SOURCE_VERSION = "0.4.166"
REPORT_FILES = ("1337-quality.html", "1337-quality.json", "1337-quality.sarif")
COUNTS = {"clean": 0, "single": 1, "large": 605}
ZONES = ("routing", "catalog", "events", "queues", "reports", "pipeline", "imports", "shipping")


def BatchPath(index: int) -> str:
    """Name an invented module in the large fixture."""

    batch, zone = divmod(index, len(ZONES))
    return f"app/{ZONES[zone]}/batch_{batch + 1:03}.py"


def Issue(rule: str, path: str, line: int, **fields: object) -> dict:
    """Describe a finding without source text or matched values."""

    return {
        "rule": rule, "path": path, "line": line, "value": None,
        "related": None, "related_line": None,
    } | fields


def ComplexityIssues() -> list[dict]:
    """Give 454 findings the layout and scores of the original synthetic demo."""

    issues = []
    for file_index in range(38):
        line = 1
        for offset in range(file_index * 12, min((file_index + 1) * 12, 454)):
            branches = 10 + offset % 21
            issues.append(Issue("python-complexity", BatchPath(file_index), line, value=branches + 1))
            line += 4 + 2 * branches
    return issues


def DuplicateIssues() -> list[dict]:
    """Keep the canonical occurrence distinct from its 108 duplicates."""

    first = BatchPath(41)
    locations = [(BatchPath(38 + index // 11), 1 + 7 * (index % 11)) for index in range(109)]
    return [
        Issue("python-duplicate", path, line, related=first, related_line=1)
        for path, line in locations if (path, line) != (first, 1)
    ]


def LargeIssues() -> list[dict]:
    """Return the same invented files, rule counts and coverage as the earlier demo."""

    lint_rules = ("ruff-F401", "ruff-F821", "ruff-B006", "ruff-F841", "ruff-F401")
    lint_lines = (1, 2, 1, 2, 1)
    lint = [Issue(lint_rules[i % 5], BatchPath(i), lint_lines[i % 5]) for i in range(48, 73)]
    redacted = [Issue("possible-secret", BatchPath(i), 1) for i in range(73, 91)]
    return sorted(ComplexityIssues() + DuplicateIssues() + lint + redacted,
                  key=lambda issue: (issue["path"], issue["line"], issue["rule"]))


def Report(case: str) -> dict:
    """Build a covered clean, single-finding or large report."""

    count = COUNTS[case]
    large = case == "large"
    syntax_issues = [{"path": "sample.py", "line": 1, "column": 1}] if count == 1 else []
    return {
        "status": "fail" if count else "pass",
        "license": {"status": "allow", "reason": "explicit-policy"},
        "markdown": {"checked": 648 if large else 1, "issues": []},
        "python": {"checked": 896 if large else 1, "issues": syntax_issues},
        "pulse": {"checked": 897 if large else 2, "max_complexity": 10,
                  "issues": LargeIssues() if large else []},
    }


def RunFixture(work: Path, report: dict | None) -> tuple[int, dict[str, str], str]:
    """Feed only synthetic data to the real action entry point."""

    output = work / "step-outputs.txt"
    env = {
        "GITHUB_WORKSPACE": str(work), "GITHUB_OUTPUT": str(output),
        "GITHUB_REPOSITORY": REPOSITORY, "GITHUB_SHA": REVISION,
        "RUNNER_TEMP": str(work), "TOOLS": ".1337-tools-0123456789",
        "QUALITY_VERSION": SOURCE_VERSION, "MAX_COMPLEXITY": "10",
        "ALLOWED_LICENSE": "Apache-2.0", "PULSE_RUFF": "unused",
        "ACTION_REF": "synthetic-fixture",
    }

    def WriteInput(_project: Path, _tools: Path, path: Path, *_args: object) -> dict:
        if report is None:
            raise ValueError("Synthetic tool failure")
        path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        return report

    errors = StringIO()
    with (patch.dict(quality_action.os.environ, env), patch("quality_action.VerifyTools"),
          patch("quality_action.Revision", return_value=REVISION),
          patch("quality_action.CheckProject", side_effect=WriteInput), redirect_stderr(errors)):
        code = quality_action.Main()

    lines = output.read_text(encoding="utf-8").splitlines() if output.exists() else []
    return code, dict(line.split("=", 1) for line in lines), errors.getvalue()


def WriteCase(destination: Path, case: str) -> None:
    """Keep the production preview and a reproducible copy of the three-file artifact."""

    destination.mkdir()
    with TemporaryDirectory() as temporary:
        code, outputs, error = RunFixture(Path(temporary), Report(case))
        if code or outputs["count"] != str(COUNTS[case]):
            raise RuntimeError(f"{case} report failed: {error}")
        (destination / "report.html").write_bytes(Path(outputs["preview"]).read_bytes())
        with ZipFile(destination / "report.zip", "w", ZIP_DEFLATED) as bundle:
            for name in REPORT_FILES:
                bundle.writestr(ZipInfo(name), (Path(outputs["directory"]) / name).read_bytes(),
                                compress_type=ZIP_DEFLATED)
        summary = Path(outputs["summary"]).read_text(encoding="utf-8")
    (destination / "summary.md").write_text(
        "[Open HTML report](report.html) · [Download HTML, SARIF and JSON](report.zip)\n\n"
        + summary, encoding="utf-8",
    )


def ShareableHtml(html: str) -> str:
    """Remove outbound navigation from an already synthetic report and keep local controls."""

    html = re.sub(
        r'<div class="revision">.*?</div>',
        '<div class="revision"><span>Synthetic demo · Source links disabled</span></div>',
        html, flags=re.DOTALL,
    )
    html = re.sub(r'<a class="brand" href="[^"]+">(.*?)</a>', r'<span class="brand">\1</span>', html)
    html = re.sub(
        r'<a class="location" href="[^"]+" aria-label="[^"]+">(<bdi>.*?</bdi>)'
        r'<span aria-hidden="true"> ↗</span></a>',
        r'<span class="location">\1</span>', html,
    )
    html = html.replace(REPOSITORY, "Synthetic report")
    if re.search(r'\b(?:https?:)?//|\bhref\s*=\s*["\'](?!#)', html) or REVISION[:12] in html:
        raise ValueError("Unexpected external navigation or revision in the shareable demo.")
    return html


def Generate(destination: Path) -> str:
    """Write three artifact samples and return the digest of the separately sanitized HTML."""

    destination.mkdir()
    for case in COUNTS:
        WriteCase(destination / case, case)
    large_page = (destination / "large/report.html").read_text(encoding="utf-8")
    demo = ShareableHtml(large_page).encode()
    demo_path = destination / "Code-Pulse-605.html"
    demo_path.write_bytes(demo)
    digest = hashlib.sha256(demo).hexdigest()
    (destination / "Code-Pulse-605.sha256").write_text(f"{digest}  {demo_path.name}\n", encoding="utf-8")
    return digest


def Main() -> None:
    """Write reports only to a new directory chosen by the caller."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="new output directory")
    options = parser.parse_args()
    print(Generate(options.destination))


if __name__ == "__main__":
    Main()
