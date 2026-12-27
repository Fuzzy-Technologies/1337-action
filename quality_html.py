# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Render a validated repository quality report as standalone HTML."""

import re
from collections import Counter
from html import escape
from pathlib import Path
from string import Template
from urllib.parse import quote, unquote

_RULES = {
    "python-syntax": ("Python syntax", "correctness"),
    "ruff-F811": ("Redefined name", "correctness"),
    "ruff-F821": ("Undefined name", "correctness"),
    "ruff-B006": ("Mutable default argument", "correctness"),
    "ruff-B008": ("Call in default argument", "correctness"),
    "ruff-B023": ("Loop variable captured by a function", "correctness"),
    "ruff-F401": ("Unused import", "maintainability"),
    "ruff-F841": ("Unused local variable", "maintainability"),
    "python-complexity": ("High complexity", "maintainability"),
    "python-duplicate": ("Duplicate code", "maintainability"),
    "possible-secret": ("Possible secret", "secrets"),
    "markdown-table": ("Markdown tables", "documentation"),
    "project-license": ("Project license", "license"),
}
_CATEGORIES = {
    "correctness": "Code correctness",
    "maintainability": "Maintainability",
    "secrets": "Potential secrets",
    "documentation": "Documentation",
    "license": "License policy",
}
_LEVEL_LABELS = {"error": "Error", "warning": "Warning"}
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


def _RenderLocation(location: dict, blob_url: str) -> str:
    """Link to a validated repository-relative path and its line when available."""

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
        f'<a class="location" href="{escape(url)}"><bdi>{escape(_DisplayPath(path))}{position}</bdi>'
        '<span aria-hidden="true">↗</span></a>'
    )


def _RenderFinding(result: dict, blob_url: str, level: str) -> str:
    """Render a SARIF finding and the original location of a duplicate, when present."""

    rule_id = result["ruleId"]
    label, category = _RULES[rule_id]
    location = _RenderLocation(result["locations"][0]["physicalLocation"], blob_url)
    original = ""

    if rule_id == "python-duplicate" and result.get("relatedLocations"):
        related = _RenderLocation(result["relatedLocations"][0]["physicalLocation"], blob_url)
        original = f'<div class="original"><span>Original occurrence</span> {related}</div>'

    return (
        f'<li class="finding" data-rule="{escape(rule_id)}" data-category="{category}" data-level="{level}">'
        f'<div class="finding-heading"><h3>{escape(label)}</h3>'
        f'<span class="severity {level}">{_LEVEL_LABELS[level]}</span>'
        f'<code class="rule">{escape(rule_id)}</code></div>'
        f'<p>{escape(result["message"]["text"])}</p>{location}{original}</li>'
    )


def _RenderCategory(category: str, count: int, total: int) -> str:
    """Render the category count and its share of all findings."""

    return (
        f'<li class="category" data-category="{category}">'
        f'<span class="category-label"><span>{_CATEGORIES[category]}</span><strong>{count:,}</strong></span>'
        f'<span class="bar" aria-hidden="true"><span style="width: {count / total:.1%}"></span></span></li>'
    )


def _Option(value: str, label: str) -> str:
    """Render one escaped choice for a finding filter."""

    return f'<option value="{escape(value)}">{escape(label)}</option>'


def _Metric(label: str, value: str, description: str = "") -> str:
    """Render a coverage term and its value, with optional detail."""

    detail = f"<span>{escape(description)}</span>" if description else ""
    return f'<div class="metric"><dt>{escape(label)}</dt><dd><strong>{escape(value)}</strong>{detail}</dd></div>'


def BuildHtml(report: dict, sarif: dict, repository: str, revision: str) -> str:
    """Render the validated quality report and SARIF generated from it."""

    if not _REPOSITORY_PATTERN.fullmatch(repository) or repository.split("/")[1] in {".", ".."}:
        raise ValueError("Invalid GitHub repository for the HTML report.")

    if not _REVISION_PATTERN.fullmatch(revision):
        raise ValueError("The HTML report requires a full Git commit SHA.")

    repository_url = f"https://github.com/{repository}"
    blob_url = f"{repository_url}/blob/{revision}"
    results = sarif["runs"][0]["results"]
    levels: Counter[str] = Counter()
    categories: Counter[str] = Counter()
    rules = set()
    findings = []

    for result in results:
        rule_id = result["ruleId"]
        level = result.get("level", "error")
        findings.append(_RenderFinding(result, blob_url, level))
        rules.add(rule_id)
        levels[level] += 1
        categories[_RULES[rule_id][1]] += 1

    severity_summary = " ".join(
        f'<span class="severity {level}">{levels[level]:,} '
        f'{label.lower() if levels[level] == 1 else label.lower() + "s"}</span>'
        for level, label in _LEVEL_LABELS.items()
        if levels[level]
    )
    category_summary = "\n".join(
        _RenderCategory(category, categories[category], len(results))
        for category in _CATEGORIES
        if categories[category]
    )

    python_count, markdown_count = report["python"]["checked"], report["markdown"]["checked"]
    pulse = report.get("pulse")
    total_count = markdown_count + (pulse["checked"] if pulse is not None else python_count)
    metrics = [
        _Metric("Python syntax", f"{python_count:,}"),
        _Metric("Markdown tables", f"{markdown_count:,}"),
    ]

    if pulse is not None:
        metrics.extend([
            _Metric("Code Pulse files", f'{pulse["checked"]:,}'),
            _Metric("Complexity limit", f'{pulse["max_complexity"]:,}'),
        ])

    license_result = report["license"]
    license_label, license_reason = _LICENSE_LABELS[license_result["status"], license_result["reason"]]
    metrics.append(_Metric("Project license", license_label, license_reason))

    passed = report["status"] == "pass"
    template = Template(Path(__file__).with_name("quality.html").read_text(encoding="utf-8"))

    return template.substitute(
        repository=escape(repository),
        repository_url=escape(repository_url),
        revision=escape(revision),
        short_revision=escape(revision[:12]),
        status="Passed" if passed else "Changes needed",
        status_class="pass" if passed else "fail",
        total_count=f"{total_count:,}",
        metrics="\n".join(metrics),
        finding_count=f"{len(results):,}",
        finding_summary="1 finding" if len(results) == 1 else f"{len(results):,} findings",
        severity_summary=severity_summary,
        category_summary=category_summary,
        overview_visibility="" if results else "hidden",
        findings="\n".join(findings),
        empty_visibility="hidden" if results else "",
        rule_options="\n".join(_Option(rule_id, label) for rule_id, (label, _) in _RULES.items() if rule_id in rules),
        category_options="\n".join(_Option(category, label) for category, label in _CATEGORIES.items() if categories[category]),
        level_options="\n".join(_Option(level, label) for level, label in _LEVEL_LABELS.items() if levels[level]),
    )
