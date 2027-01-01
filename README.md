# 1337 Code Pulse

See what needs attention in a Python repository before you merge. Code Pulse checks the files in your GitHub Actions checkout and puts findings and source links in an interactive report you can open from the run summary or download for offline review.

[![1337 Code Pulse sample report with a complexity warning, a duplicate, an unused import and a possible secret](docs/code-pulse.png)](docs/code-pulse.png)

*Demo with synthetic inputs. Select the image to enlarge it.*

## Quick start

On a GitHub-hosted Ubuntu runner, add this step after checkout.

```yaml
- uses: Fuzzy-Technologies/1337-action@v1
```

For a complete setup, save this [example workflow](.github/workflows/quickstart.yml) as `.github/workflows/1337-quality.yml` in your repository. Set `allowed-license` to your project's SPDX license identifier.

```yaml
name: 1337 Code Pulse
on: [pull_request, workflow_dispatch]

permissions:
  contents: read

jobs:
  quality:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1
        with:
          persist-credentials: false
      - uses: Fuzzy-Technologies/1337-action@v1
        id: quality
        with:
          allowed-license: 'Apache-2.0'
```

## Read the report

Open **Actions → workflow run → Summary → Open HTML report**. Filter findings by category, rule or severity, or search by file. If the link downloads the HTML, open the file in your browser. You can also find the standalone HTML and the ZIP (HTML, SARIF and JSON) under **Artifacts**. GitHub applies your repository's artifact retention policy.

Findings are advisory by default. Set `fail-on-findings: 'true'` to fail the step after the reports are saved. Check the coverage counts before treating a clean report as a pass. If the action fails or a report is missing, check the step log. See [report and failure details](docs/action-reference.md#reports-and-failures).

## Checks

| Category         | What it checks                                                        | Coverage and limitations                                  | Default  |
| ---------------- | --------------------------------------------------------------------- | --------------------------------------------------------- | -------- |
| Python syntax    | Parse errors in Python files                                          | Both source versions                                      | Advisory |
| Python lint      | Seven Ruff rules for common Python mistakes                           | 0.4.166 only. Uses its own Ruff settings.                 | Advisory |
| Complexity       | Python functions above the McCabe limit                               | 0.4.166 only. Default limit is 10.                        | Advisory |
| Duplicates       | Matching syntax trees of Python function bodies                       | 0.4.166 only. Renamed variables can prevent a match.      | Advisory |
| Possible secrets | Likely embedded secrets in Python and supported configuration files   | 0.4.166 only. Heuristic matches with values omitted.      | Advisory |
| Markdown         | Table alignment                                                       | Both source versions                                      | Advisory |
| Project license  | The root `pyproject.toml` license against one allowed SPDX identifier | Both source versions. Missing metadata is `not_assessed`. | Advisory |

The action reads supported Git-tracked files in the checked-out working tree. It never runs project code. Runtime behavior, dependency vulnerabilities, Git history and untracked files are outside its scope.

## For AI agents

> Add the [Quick start workflow](#quick-start) only to the repository I explicitly select.\
> Keep findings advisory and SARIF upload off. Show me the workflow diff before running it.

## Reference

`uses: Fuzzy-Technologies/1337-action@v1` selects the action release line. The `version` input selects the pinned 1337 checks. Its default is `0.4.166`. Set `version: '0.4.164'` to keep the original three checks.

The default workflow uses `contents: read`. See the [action reference](docs/action-reference.md) for input defaults, runner support, permissions, storage and upgrade notes. See also the [action definition](action.yml), [release notes](docs/releases/v1.1.0.md) and [Marketplace readiness checklist](docs/marketplace-readiness.md).
