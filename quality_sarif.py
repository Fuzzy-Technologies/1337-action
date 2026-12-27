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
_PULSE_RULES = {
    "ruff-F401": "Remove the unused import or explicitly export it.",
    "ruff-F811": "Remove the redefinition of an unused name.",
    "ruff-F821": "Define the referenced name before using it.",
    "ruff-F841": "Remove or use the unused local variable.",
    "ruff-B006": "Create a fresh mutable value inside the function.",
    "ruff-B008": "Avoid calling a function in a default argument.",
    "ruff-B023": "Bind the loop variable explicitly in this closure.",
    "python-complexity": "Simplify branching or extract a smaller function.",
    "python-duplicate": "Review this repeated function body and the linked original.",
    "possible-secret": "Review the possible embedded secret privately. Rotate it if genuine.",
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


def _BaseResults(
    python_issues: list[object], markdown_issues: list[object], license_message: str | None,
) -> list[dict[str, object]]:
    """Resolve the original three checks into locations."""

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

    if license_message:
        results.append(_Result("project-license", "pyproject.toml", message=license_message))

    return results


def _Line(value: object) -> int:
    """Only accept positive one-based line numbers."""

    if type(value) is not int or value < 1:
        raise ValueError("Invalid source line.")

    return value


def _PulseResult(issue: object, limit: int) -> dict[str, object]:
    """Accept only the closed metadata contract. Never forward a source diagnostic."""

    keys = {"path", "line", "rule", "related", "related_line", "value"}

    if not isinstance(issue, dict) or issue.keys() != keys:
        raise ValueError("Unexpected Code Pulse finding fields.")

    rule = issue["rule"]

    if not isinstance(rule, str) or rule not in _PULSE_RULES:
        raise ValueError("Unexpected Code Pulse rule.")

    uri = _ArtifactUri(issue["path"], "" if rule == "possible-secret" else ".py")
    line = _Line(issue["line"])
    score = issue["value"]
    message = _PULSE_RULES[rule]

    if rule == "python-complexity":
        if type(score) is not int or score <= limit:
            raise ValueError("Invalid complexity score.")

        message = f"McCabe complexity {score} exceeds {limit}. {message}"

    elif score is not None:
        raise ValueError("Unexpected metric.")

    result = _Result(rule, uri, line=line, message=message)
    result["level"] = "error" if rule in {"possible-secret", "ruff-F821"} else "warning"

    if rule == "python-duplicate":
        original = _ArtifactUri(issue["related"], ".py")
        start = _Line(issue["related_line"])

        if (original, start) == (uri, line):
            raise ValueError("Duplicate refers to itself.")

        result["relatedLocations"] = [{
            "id": 1, "message": {"text": "First occurrence"},
            "physicalLocation": {
                "artifactLocation": {"uri": original}, "region": {"startLine": start},
            },
        }]

    elif issue["related"] is not None or issue["related_line"] is not None:
        raise ValueError("Unexpected related location.")

    return result


def _PulseResults(section: object, python_count: int) -> tuple[int, list[dict[str, object]]]:
    """Verify coverage and the threshold before accepting any additional findings."""

    if not isinstance(section, dict) or section.keys() != {"checked", "issues", "max_complexity"}:
        raise ValueError("Invalid Code Pulse report.")

    checked, limit, issues = section["checked"], section["max_complexity"], section["issues"]

    if type(checked) is not int or checked < python_count or type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("Invalid Code Pulse metrics.")

    if not isinstance(issues, list) or (not checked and issues):
        raise ValueError("Invalid Code Pulse issues.")

    results = [_PulseResult(issue, limit) for issue in issues]

    if not python_count and any(item["ruleId"] != "possible-secret" for item in results):
        raise ValueError("Python finding without Python coverage.")

    return checked, results


def _License(section: object) -> tuple[str, str | None]:
    """Select a human message only for a recognized policy decision."""

    if not isinstance(section, dict) or section.keys() != {"status", "reason"}:
        raise ValueError("Invalid project license decision.")

    status, reason = section["status"], section["reason"]

    if not isinstance(status, str) or not isinstance(reason, str) or (
        reason not in _LICENSE_MESSAGES.get(status, {})
    ):
        raise ValueError("Invalid project license status or reason.")

    return status, _LICENSE_MESSAGES[status][reason]


def BuildSarif(report: dict[str, object], version: str) -> dict[str, object]:
    """Convert either supported source report to SARIF without source snippets."""

    if not isinstance(version, str) or not version.strip() or not version.isprintable():
        raise ValueError("Invalid version.")

    base = {"status", "license", "markdown", "python"}

    if not isinstance(report, dict) or report.keys() not in (base, base | {"pulse"}):
        raise ValueError("Invalid report shape.")

    status, license_message = _License(report["license"])
    python_count, python_issues = _IssueList(report["python"])
    markdown_count, markdown_issues = _IssueList(report["markdown"])
    results = _BaseResults(python_issues, markdown_issues, license_message)
    rules = _RULES.copy()
    checked = python_count

    if "pulse" in report:
        checked, extra = _PulseResults(report["pulse"], python_count)
        results.extend(extra)
        rules.update(_PULSE_RULES)

    if not (checked or markdown_count) and status == "not_assessed":
        raise ValueError("No assessed inputs.")

    if report["status"] != ("fail" if results else "pass"):
        raise ValueError("Report status contradicts its results.")

    return {
        "$schema": _SCHEMA,
        "version": "2.1.0",
        "runs": [{
            "tool": {"driver": {
                "name": "1337 Code Pulse",
                "version": version,
                "informationUri": "https://github.com/Fuzzy-Technologies/1337-action",
                "rules": [
                    {"id": rule_id, "shortDescription": {"text": description}}
                    for rule_id, description in rules.items()
                ],
            }},
            "columnKind": "unicodeCodePoints",
            "results": results,
        }],
    }
