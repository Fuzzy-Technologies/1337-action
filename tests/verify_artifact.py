"""Verify the standalone action artifacts against the tracked test fixture."""

import json
import os
import sys
from pathlib import Path


def Main() -> None:
    """Compare the downloaded JSON, SARIF and HTML to the expected fixture."""

    download = Path(sys.argv[1])
    line = int(sys.argv[2])
    expected_python = [{"path": "main.py", "line": line, "column": 1}] if line else []
    expected = {
        "status": "fail" if line else "pass",
        "license": {"status": "allow", "reason": "explicit-policy"},
        "markdown": {"checked": 1, "issues": []},
        "python": {"checked": 1, "issues": expected_python},
    }
    metadata = os.environ.get("FIXTURE") == "table-and-license"

    if metadata:
        expected["status"] = "fail"
        expected["license"] = {"status": "unknown", "reason": "unconfigured-atoms"}
        expected["markdown"] = {"checked": 1, "issues": ["README.md"]}

    # The gated run uses line two to locate its own artifact when outputs are unavailable.
    candidates = ([download / "1337-quality.json"] if os.environ.get("ARTIFACT_ID")
                  else download.rglob("1337-quality.json"))
    matches = [
        path.parent
        for path in candidates
        if json.loads(path.read_text(encoding="utf-8")) == expected
    ]
    assert len(matches) == 1, f"Expected exactly one quality JSON matching {expected}"
    (artifact,) = matches
    assert {path.name for path in artifact.iterdir()} == {
        "1337-quality.json", "1337-quality.sarif", "1337-quality.html",
    }, "Artifact must contain exactly the three quality reports"

    sarif = json.loads((artifact / "1337-quality.sarif").read_text(encoding="utf-8"))
    assert sarif["version"] == "2.1.0", "Unexpected SARIF document version"
    (run,) = sarif["runs"]
    driver = run["tool"]["driver"]
    assert driver["name"] == "1337 repository quality", "Unexpected SARIF driver name"
    assert driver["version"] == "0.4.164", "Unexpected SARIF driver version"
    results = run["results"]
    expected_rules = (["markdown-table", "project-license"] if metadata
                      else ["python-syntax"] if line else [])
    assert [r["ruleId"] for r in results] == expected_rules, "Unexpected SARIF rules"

    if metadata:
        uris = [r["locations"][0]["physicalLocation"]["artifactLocation"]["uri"] for r in results]
        assert uris == ["README.md", "pyproject.toml"], "Unexpected table or license location"

    if line:
        (result,) = results
        assert result["ruleId"] == "python-syntax", "SARIF must identify the syntax rule"
        (location,) = result["locations"]
        physical = location["physicalLocation"]
        assert physical["artifactLocation"]["uri"] == "main.py", "Unexpected SARIF source path"
        assert physical["region"]["startLine"] == line, "Unexpected SARIF source line"
        assert physical["region"]["startColumn"] == 1, "Unexpected SARIF source column"

    html = (artifact / "1337-quality.html").read_text(encoding="utf-8").lower()
    assert html.lstrip().startswith("<!doctype html>"), "Missing HTML document type"
    assert "1337" in html, "HTML must identify the quality report"
    assert not line or "python-syntax" in html, "HTML must identify the syntax finding"


if __name__ == "__main__":
    Main()
