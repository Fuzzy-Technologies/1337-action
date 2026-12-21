# 1337 for GitHub Actions

**[Copy the working example](.github/workflows/1337-quality.yml)** to check Python
syntax, Markdown table alignment and the license declared in `pyproject.toml`
on pull requests. The report is JSON. These checks do not assess vulnerabilities
or produce SARIF.

## Add the check to your repository

1. Save the YAML below as `.github/workflows/1337-quality.yml`.
2. Set `allowed-license` to the SPDX identifier your project allows, such as
   `MIT` or `Apache-2.0`.
3. Open a pull request and look for **1337 repository quality** in the checks.

```yaml
name: 1337 repository quality
on: [pull_request]

permissions:
  contents: read

jobs:
  quality:
    uses: Fuzzy-Technologies/1337/.github/workflows/1337-repository.yml@f4f438b4e1a62ef89652ea4a790e5b855b421114
    with:
      allowed-license: Apache-2.0
```

Already have a workflow? Copy only the `quality` job under your existing
`jobs` key and allow it to read repository contents. The
[reusable workflow](https://github.com/Fuzzy-Technologies/1337/blob/f4f438b4e1a62ef89652ea4a790e5b855b421114/.github/workflows/1337-repository.yml)
handles checkout and Python 3.13 setup on Ubuntu. It reads tracked files
without running project code.

## Read the result

Open **Actions → 1337 repository quality → the run → Artifacts**.
Download `1337-quality-<run ID>-<attempt>` and open `1337-quality.json`.

- **Pass** means the covered checks passed. Check the file counts. If the root
  `pyproject.toml` or license declaration is missing, the license result is
  `not_assessed`, even when the repository has a `LICENSE` file.
- **Failed check** uploads the report before failing the job. Inspect the file
  locations and license decision in the JSON.
- **Incomplete run** can fail without a report, for example when there are no
  supported files or the project metadata is invalid. Check the failed step.

## Can I use this repository as an action?

The example calls an entire job with `jobs.quality.uses`. A standalone action
would run inside `steps` and need an `action.yml` at the repository root.
This repository has no released action or `v1` tag yet.
[Track the standalone action](https://github.com/Fuzzy-Technologies/1337/issues/614).
