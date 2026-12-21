# 1337 Repository Quality

Check tracked Python files for syntax errors, tracked Markdown tables for
alignment, and the license declared in the root `pyproject.toml`. A missing
file or license declaration produces `not_assessed` for the license check.

[Copy the workflow](.github/workflows/quickstart.yml) · [Test run](https://github.com/Fuzzy-Technologies/1337-action/actions/runs/50900760576) · [1337](https://github.com/Fuzzy-Technologies/1337)

This action produces a standalone HTML report, SARIF 2.1.0 and JSON.
It does not execute project code or assess vulnerabilities.

## Add the action

Save the YAML below as `.github/workflows/1337-quality.yml`. Choose the SPDX
identifier your project allows. The action sets up Python 3.13 on a
GitHub-hosted Ubuntu runner. No Docker or manual installation is required.

```yaml
name: 1337 Repository Quality
on: [pull_request]

permissions:
  contents: read

jobs:
  quality:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1
        with:
          persist-credentials: false
      - uses: Fuzzy-Technologies/1337-action@99fe8012e87ae9fa02d115ce0687fc75d5a9dc07
        id: quality
        with:
          version: '0.4.164'
          allowed-license: 'Apache-2.0'
```

The example pins the tested **v1.0.0 candidate**. After publication, use
`@v1` to follow v1 updates or `@v1.0.0` to select the first release.
The `version` input selects the quality tools independently of the action tag.
Unsupported versions fail before creating a report.

## Inputs

| Input              | Default      | Description                                                                                                               |
| ------------------ | ------------ | ------------------------------------------------------------------------------------------------------------------------- |
| `version`          | `0.4.164`    | Selects the exact supported repository-quality tools version. Uses the pinned source at patch 164, independently of PyPI. |
| `allowed-license`  | `Apache-2.0` | A single SPDX license identifier.                                                                                         |
| `fail-on-findings` | `false`      | Set to `true` to fail on findings after the report artifact is available.                                                 |
| `upload-sarif`     | `false`      | Set to `true` to send the quality SARIF report to GitHub Code Scanning. This requires `security-events: write`.           |

For SARIF upload from a private repository, set `upload-sarif: true` and give
the job these permissions.

```yaml
permissions:
  actions: read
  contents: read
  security-events: write
```

## Read the result

Open the workflow run, select **Artifacts** and download the archive containing `1337-quality.json`,
`1337-quality.sarif`, and `1337-quality.html`. Open the self-contained HTML
report in a browser to filter findings offline, switch between light and dark
themes, and follow GitHub links to files at the checked revision.

By default, findings leave the step successful. To require a clean result,
add `fail-on-findings: 'true'` under `with` in the action step. Both modes retain the
reports before applying the gate. Analysis or reporting errors fail the step.

If no supported files or license declaration are available, the step fails.

Use `steps.quality.outputs` to read `findings-count`, `artifact-name`,
`artifact-id`, `artifact-url`, `sarif-file`, and `html-file`.

The [reusable workflow example](.github/workflows/1337-quality.yml) runs as a
job and produces a JSON report only.
