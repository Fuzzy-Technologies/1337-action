"""Verify the standalone action artifacts against the tracked test fixture."""

import json
import os
import sys
import tomllib
from pathlib import Path
from typing import Any

REPORT_FILES = {"1337-quality.json", "1337-quality.sarif", "1337-quality.html"}
SARIF_RULES = {
    "python-syntax", "markdown-table", "project-license",
    "ruff-F401", "ruff-F811", "ruff-F821", "ruff-F841", "ruff-B006", "ruff-B008", "ruff-B023",
    "python-complexity", "python-duplicate", "possible-secret",
}


def ExpectedReport(fixture: str, line: int) -> dict[str, Any]:
    """Describe the findings and checked files for a consumer fixture."""

    python_issues = [{"path": "main.py", "line": line, "column": 1}] if line else []
    expected = {
        "status": "fail" if line else "pass",
        "license": {"status": "allow", "reason": "explicit-policy"},
        "markdown": {"checked": 1, "issues": []},
        "python": {"checked": 1, "issues": python_issues},
        "pulse": {"checked": 2, "issues": [], "max_complexity": 10},
    }

    if fixture == "table-and-license":
        expected["status"] = "fail"
        expected["license"] = {"status": "unknown", "reason": "unconfigured-atoms"}
        expected["markdown"] = {"checked": 1, "issues": ["README.md"]}

    if fixture == "extended-findings":
        expected["status"] = "fail"
        expected["pulse"]["issues"] = [
            {"path": "main.py", "line": 1, "rule": "ruff-F401",
             "value": None, "related": None, "related_line": None},
            {"path": "main.py", "line": 4, "rule": "python-complexity",
             "value": 12, "related": None, "related_line": None},
            {"path": "main.py", "line": 47, "rule": "python-duplicate",
             "value": None, "related": "main.py", "related_line": 34},
            {"path": "pyproject.toml", "line": 5, "rule": "possible-secret",
             "value": None, "related": None, "related_line": None},
        ]

    return expected


def FindReports(download: Path, expected: dict[str, Any]) -> Path:
    """Use the exact JSON to identify the gated ZIP even when outputs are absent."""

    matches = [
        path.parent
        for path in download.rglob("1337-quality.json")
        if json.loads(path.read_bytes()) == expected
    ]
    assert len(matches) == 1, f"Expected exactly one quality ZIP with JSON matching {expected}"
    (artifact,) = matches
    assert {path.name for path in artifact.iterdir()} == REPORT_FILES, (
        "The quality ZIP must contain exactly the three reports"
    )

    return artifact


def VerifySarif(sarif: dict[str, Any], expected: dict[str, Any]) -> set[str]:
    """Require the action driver and a result at each expected source location."""

    assert sarif["version"] == "2.1.0", "Unexpected SARIF document version"
    (run,) = sarif["runs"]
    driver = run["tool"]["driver"]
    assert driver["name"] == "1337 Code Pulse", "Unexpected SARIF driver name"
    assert driver["version"] == "1.1.0", "Unexpected SARIF driver version"
    declared_rules = [rule["id"] for rule in driver["rules"]]
    assert set(declared_rules) == SARIF_RULES and len(declared_rules) == len(SARIF_RULES), (
        "Unexpected or repeated SARIF rule declarations"
    )

    locations = {
        issue["rule"]: (issue["path"], issue["line"]) for issue in expected["pulse"]["issues"]
    }
    related = {
        issue["rule"]: (issue["related"], issue["related_line"])
        for issue in expected["pulse"]["issues"]
        if issue["related"] is not None
    }

    if expected["markdown"]["issues"]:
        locations.update({"markdown-table": ("README.md", None), "project-license": ("pyproject.toml", None)})

    if expected["python"]["issues"]:
        (issue,) = expected["python"]["issues"]
        locations["python-syntax"] = (issue["path"], issue["line"])

    results = run["results"]
    result_rules = {result["ruleId"] for result in results}
    assert result_rules == locations.keys() and len(results) == len(locations), "Unexpected SARIF results"
    assert result_rules <= set(declared_rules), "SARIF results must use declared rules"

    for result in results:
        rule = result["ruleId"]
        (location,) = result["locations"]
        physical = location["physicalLocation"]
        uri = physical["artifactLocation"]["uri"]
        region = physical.get("region", {})
        assert (uri, region.get("startLine")) == locations[rule], f"Unexpected SARIF location for {rule}"

        if rule == "python-syntax":
            assert region.get("startColumn") == 1, "Unexpected SARIF source column"

        if rule in related:
            (original,) = result["relatedLocations"]
            original_location = original["physicalLocation"]
            original_uri = original_location["artifactLocation"]["uri"]
            original_line = original_location["region"]["startLine"]
            assert (original_uri, original_line) == related[rule], "Unexpected SARIF duplicate origin"

    return result_rules


def VerifyHtml(html_bytes: bytes, standalone: Path, name: str, rules: set[str]) -> None:
    """Read the raw HTML artifact and require the exact byte content from the ZIP."""

    matches = [path for path in standalone.rglob(name) if path.is_file()]
    assert len(matches) == 1, f"Missing or repeated standalone HTML artifact {name}"
    (page,) = matches
    assert page.read_bytes() == html_bytes, "The standalone HTML bytes differ from the quality ZIP's HTML"
    html = html_bytes.decode("utf-8").lower()
    assert html.lstrip().startswith("<!doctype html>"), "Missing HTML document type"
    assert "1337" in html, "HTML must identify the quality report"
    assert all(rule.lower() in html for rule in rules), "Missing HTML finding identifiers"


def Main() -> None:
    """Compare the downloaded reports with the source fixture and each other."""

    download = Path(sys.argv[1])
    standalone = Path(sys.argv[2])
    line = int(sys.argv[3])
    fixture = os.environ["FIXTURE"]
    expected = ExpectedReport(fixture, line)
    artifact = FindReports(download, expected)
    filename = os.environ.get("HTML_ARTIFACT_NAME") or f"{artifact.name}.html"
    sarif = json.loads((artifact / "1337-quality.sarif").read_bytes())
    rules = VerifySarif(sarif, expected)
    VerifyHtml((artifact / "1337-quality.html").read_bytes(), standalone, filename, rules)

    if fixture == "extended-findings":
        manifest = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
        literal = manifest["tool"]["pulse-fixture"]["api_key"].encode()
        assert all(literal not in (artifact / name).read_bytes() for name in REPORT_FILES), (
            "Quality reports must redact the credential-shaped fixture value"
        )


if __name__ == "__main__":
    Main()
