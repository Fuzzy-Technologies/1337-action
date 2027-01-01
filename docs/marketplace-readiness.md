# GitHub Marketplace readiness

Use this checklist for a future, separately authorized Code Pulse release.

## GitHub requirements

- [ ] Confirm the repository is public and contains a single root action metadata file, [`action.yml`](../action.yml).
- [ ] Check that `1337 Code Pulse` is available as a Marketplace action name and satisfies GitHub's restrictions on account names, categories and reserved feature names.
- [ ] Validate the name, description, input defaults, output mappings and composite steps against the candidate release. Optional branding uses the supported `activity` icon and `purple` color.
- [ ] Have an organization owner confirm the Marketplace Developer Agreement is accepted and the authorized publisher has two-factor authentication. Confirm the primary listing category and any secondary category.

See [GitHub's publishing requirements](https://docs.github.com/en/actions/how-tos/create-and-publish-actions/publish-in-github-marketplace) and [action metadata reference](https://docs.github.com/en/actions/reference/workflows-and-actions/metadata-syntax).

## Release checks

- [ ] Review the listing copy, [Quick start](../README.md#quick-start), synthetic screenshot and [action reference](action-reference.md) against the candidate commit.
- [ ] Run the consumer example against a synthetic fixture. Verify advisory and gated outcomes, legacy and default source behavior, summary links, both artifacts and optional SARIF upload in an authorized repository.
- [ ] Record the tested commit and the proposed release tag. Confirm compatibility for current users and handle any update to the floating `v1` ref as a separate release decision.
