# 1337 Repository Quality

Check tracked Python files for syntax errors, tracked Markdown tables for
alignment, and the license declared in the root `pyproject.toml`. A missing
file or license declaration produces `not_assessed` for the license check.

Only these three quality checks run. Project code is never executed.

## Add the action

Save this as `.github/workflows/1337-quality.yml`. The action sets up Python
3.13 directly on a GitHub-hosted Ubuntu runner.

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
      - uses: Fuzzy-Technologies/1337-action@docs/repository-quality-example
        id: quality
```

The example follows the current review branch. After publication, use `@v1` to follow v1 updates or
`@v1.0.0` to select that release. The `version` input selects the tools source
independently of the action release.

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

A step with findings can still pass by default. To require a clean result,
add `with: {fail-on-findings: 'true'}` to the action step. Both modes retain the
reports before applying the gate. Analysis or reporting errors fail the step.

Use `steps.quality.outputs` to read `findings-count`, `artifact-name`,
`artifact-id`, `artifact-url`, `sarif-file`, and `html-file`.

The [reusable workflow example](.github/workflows/1337-quality.yml) runs as a
job and produces a JSON report only.
