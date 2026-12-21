# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Convert repository quality JSON to a SARIF 2.1.0 log."""

from urllib.parse import quote

_SCHEMA = "https://docs.oasis-open.org/sarif/sarif/v2.1.0/os/schemas/sarif-schema-2.1.0.json"
_RULES = {
    "python-syntax": "Python source contains a syntax error.",
    "markdown-table": "Markdown table alignment needs correction.",
    "project-license": "The declared project license must satisfy the configured SPDX policy.",
}
_LICENSE_MESSAGES: dict[str, dict[str, str | None]] = {
    "allow": {"explicit-policy": None},
    "deny": {"explicit-policy": "The declared project license is denied by the SPDX policy."},
    "unknown": {
        "unsupported-expression": "The project license declaration could not be evaluated.",
        "unconfigured-atoms": "The SPDX policy does not cover the project license declaration.",
    },
    "not_assessed": {"pyproject-absent": None, "pyproject-untracked": None, "license-absent": None},
}


def _ArtifactUri(path: object, suffix: str) -> str:
    """Encode a canonical repository-relative path as a URI reference."""

    if not isinstance(path, str) or not path.endswith(suffix) or "\0" in path:
        raise ValueError("Invalid quality issue path.")

    if any(part in {"", ".", ".."} for part in path.split("/")):
        raise ValueError("Quality issue paths must be relative to the repository root.")

    return quote(path, safe="/", errors="surrogateescape")


def _Result(
    rule_id: str,
    uri: str,
    *,
    message: str | None = None,
    line: object = None,
    column: object = None,
) -> dict[str, object]:
    """Build a result using only fixed diagnostics and validated locations."""

    if (line is not None and type(line) is not int) or (
        column is not None and type(column) is not int
    ):
        raise ValueError("Invalid Python syntax position.")

    physical_location: dict[str, object] = {"artifactLocation": {"uri": uri}}

    if type(line) is int and line > 0:
        region = {"startLine": line}

        # CPython mixes byte offsets and code points. Only column one is unambiguous.
        if column == 1:
            region["startColumn"] = column

        physical_location["region"] = region

    return {
        "ruleId": rule_id,
        "level": "error",
        "message": {"text": message or _RULES[rule_id]},
        "locations": [{"physicalLocation": physical_location}],
    }


def _IssueList(section: object) -> tuple[int, list[object]]:
    """Read a check section and verify its issue count fits its coverage."""

    if not isinstance(section, dict) or section.keys() != {"checked", "issues"}:
        raise ValueError("Invalid repository quality check section.")

    checked, issues = section["checked"], section["issues"]

    if type(checked) is not int or not isinstance(issues, list) or len(issues) > checked:
        raise ValueError("Invalid repository quality check counts.")

    return checked, issues


def BuildSarif(report: dict[str, object], version: str) -> dict[str, object]:
    """Convert a complete quality report and reject malformed or contradictory data."""

    if not isinstance(version, str) or not version.strip() or not version.isprintable():
        raise ValueError("Invalid repository quality tool version.")

    if not isinstance(report, dict) or report.keys() != {"status", "license", "markdown", "python"}:
        raise ValueError("Invalid repository quality report shape.")

    license_result = report["license"]

    if not isinstance(license_result, dict) or license_result.keys() != {"status", "reason"}:
        raise ValueError("Invalid project license decision.")

    status, reason = license_result["status"], license_result["reason"]

    if not isinstance(status, str) or not isinstance(reason, str) or (
        reason not in _LICENSE_MESSAGES.get(status, {})
    ):
        raise ValueError("Invalid project license status or reason.")

    python_count, python_issues = _IssueList(report["python"])
    markdown_count, markdown_issues = _IssueList(report["markdown"])

    if not (python_count or markdown_count) and status == "not_assessed":
        raise ValueError("Repository quality report has no assessed inputs.")

    results = []
    seen_uris = set()

    for issue in python_issues:
        if not isinstance(issue, dict) or issue.keys() != {"path", "line", "column"}:
            raise ValueError("Invalid Python syntax issue.")

        uri = _ArtifactUri(issue["path"], ".py")

        if uri in seen_uris:
            raise ValueError("Duplicate Python issue path.")

        seen_uris.add(uri)
        results.append(_Result("python-syntax", uri, line=issue["line"], column=issue["column"]))

    for path in markdown_issues:
        uri = _ArtifactUri(path, ".md")

        if uri in seen_uris:
            raise ValueError("Duplicate Markdown issue path.")

        seen_uris.add(uri)
        results.append(_Result("markdown-table", uri))

    license_message = _LICENSE_MESSAGES[status][reason]

    if license_message:
        results.append(_Result("project-license", "pyproject.toml", message=license_message))

    if report["status"] != ("fail" if results else "pass"):
        raise ValueError("Repository quality status contradicts its results.")

    return {
        "$schema": _SCHEMA,
        "version": "2.1.0",
        "runs": [{
            "tool": {"driver": {
                "name": "1337 repository quality",
                "version": version,
                "rules": [
                    {"id": rule_id, "shortDescription": {"text": description}}
                    for rule_id, description in _RULES.items()
                ],
            }},
            "columnKind": "unicodeCodePoints",
            "results": results,
        }],
    }
