# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Render a validated repository quality report as standalone HTML."""

import re
from html import escape
from pathlib import Path
from string import Template
from urllib.parse import quote, unquote

_RULE_LABELS = {
    "python-syntax": "Python syntax",
    "markdown-table": "Markdown tables",
    "project-license": "Project license",
}
_LICENSE_LABELS = {
    ("allow", "explicit-policy"): ("Allowed", "Matches the configured SPDX policy."),
    ("deny", "explicit-policy"): ("Denied", "The configured SPDX policy denies the declaration."),
    ("unknown", "unsupported-expression"): ("Unknown", "The declaration could not be evaluated."),
    ("unknown", "unconfigured-atoms"): ("Unknown", "The policy does not cover the declaration."),
    ("not_assessed", "pyproject-absent"): ("Not assessed", "The root pyproject.toml is absent."),
    ("not_assessed", "pyproject-untracked"): ("Not assessed", "The root pyproject.toml is untracked."),
    ("not_assessed", "license-absent"): ("Not assessed", "No license is declared in pyproject.toml."),
}
_REPOSITORY_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+")
_REVISION_PATTERN = re.compile(r"[0-9a-fA-F]{40}")


def _DisplayPath(path: str) -> str:
    """Display text in a single readable line, including paths with control characters."""

    return "".join(character if character.isprintable() else ascii(character)[1:-1] for character in path)


def _RenderFinding(result: dict, blob_url: str) -> str:
    """Render an escaped finding linked to a repository-relative path."""

    rule_id = result["ruleId"]
    label = _RULE_LABELS[rule_id]
    location = result["locations"][0]["physicalLocation"]
    path = unquote(location["artifactLocation"]["uri"], errors="surrogateescape")

    if "\0" in path or any(part in {"", ".", ".."} for part in path.split("/")):
        raise ValueError("Invalid repository quality finding path.")

    url = f"{blob_url}/{quote(path, safe='/', errors='surrogateescape')}"
    position = ""
    region = location.get("region", {})
    line, column = region.get("startLine"), region.get("startColumn")

    if type(line) is int and line > 0:
        url += f"#L{line}"
        position = f":{line}"

        if type(column) is int and column > 0:
            position += f":{column}"

    return (
        f'<li class="finding" data-rule="{escape(rule_id)}">'
        f'<div class="finding-heading"><strong>{escape(label)}</strong>'
        f'<code class="rule">{escape(rule_id)}</code></div>'
        f'<p>{escape(result["message"]["text"])}</p>'
        f'<a class="location" href="{escape(url)}"><bdi>{escape(_DisplayPath(path))}{position}</bdi>'
        '<span aria-hidden="true">↗</span></a></li>'
    )


def BuildHtml(report: dict, sarif: dict, repository: str, revision: str) -> str:
    """Render the validated quality report and SARIF generated from it."""

    if not _REPOSITORY_PATTERN.fullmatch(repository) or repository.split("/")[1] in {".", ".."}:
        raise ValueError("Invalid GitHub repository for the HTML report.")

    if not _REVISION_PATTERN.fullmatch(revision):
        raise ValueError("The HTML report requires a full Git commit SHA.")

    repository_url = f"https://github.com/{repository}"
    results = sarif["runs"][0]["results"]
    findings = "\n".join(_RenderFinding(result, f"{repository_url}/blob/{revision}") for result in results)
    used_rules = {result["ruleId"] for result in results}
    options = "\n".join(
        f'<option value="{escape(rule_id)}">{escape(label)}</option>'
        for rule_id, label in _RULE_LABELS.items()
        if rule_id in used_rules
    )
    python_count, markdown_count = report["python"]["checked"], report["markdown"]["checked"]
    license_result = report["license"]
    license_label, license_reason = _LICENSE_LABELS[license_result["status"], license_result["reason"]]
    passed = report["status"] == "pass"
    template = Template(Path(__file__).with_name("quality.html").read_text(encoding="utf-8"))

    return template.substitute(
        repository=escape(repository), repository_url=escape(repository_url), revision=escape(revision),
        short_revision=escape(revision[:12]), status="Passed" if passed else "Changes needed",
        status_class="pass" if passed else "fail", total_count=f"{python_count + markdown_count:,}",
        python_count=f"{python_count:,}", python_description="Syntax checked" if python_count else "No tracked Python files",
        markdown_count=f"{markdown_count:,}",
        markdown_description="Table alignment checked" if markdown_count else "No tracked Markdown files",
        finding_count=f"{len(results):,}", finding_summary="1 finding" if len(results) == 1 else f"{len(results):,} findings",
        license_label=escape(license_label), license_reason=escape(license_reason),
        findings=findings, rule_options=options, empty_visibility="hidden" if results else "",
    )
