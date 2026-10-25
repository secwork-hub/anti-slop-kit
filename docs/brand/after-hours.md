# After Hours — anti-slop-kit

This is the text-quality member of the AMEOBIUS repository identity. It shares the layout and color tokens of the opendaw-mcp pilot, but uses its own editorial mark.

## Identity

- Canvas: `#101113`.
- Project panel: `#1b1e24`.
- Primary type: `#f2f3ed`.
- Secondary type: `#c3c9d5`.
- Editorial accent: `#a3bfff`.
- Rules: `#626b7b`.
- Font: Arial / Helvetica / system sans. Bold display type, normal body text.

The underlined Aa is a project mark, not a sample result or a proof of correctness. The light-blue underline is not a success indicator. No scores, test totals, versions or CI verdicts belong in the permanent artwork. Keep the language standards attributed to their authors; do not copy their specification text.

## Assets

| Source | Native size | Use |
|---|---|---|
| `assets/brand/readme-cover.svg` | 1600 x 560 | README cover |
| `assets/brand/avatar.svg` | 512 x 512 | Project-avatar source |
| `assets/brand/social-preview.svg` | 1280 x 640 | Social-preview source |

SVG sources have opaque backgrounds and work in light and dark themes. Raster exports for project settings are supplied separately; this MR does not apply settings. Export each SVG at its native size and verify the font, safe margins and contrast. Check the avatar at small sizes and with a circular crop. Do not add a colored approval checkmark to the identity.

## README rules

- Start with purpose, supported languages and links to setup, CLI, agent tools and examples.
- State that the linters check patterns, not truth or prose quality in general.
- Keep the existing install commands, score caveats, measured-result sources, runtime limits and license intact.
- Run the repository's gate. Do not raise the README baseline to admit new marketing text.
- Do not write test totals or sample scores into new repository prose.
- The header keeps Python and license badges. It removes the GitHub Actions badge, since the README's gate section records account-wide disabled Actions. It also removes the decorative style and Dependabot badges; this is not a change to those tools or settings.

## Proposed GitLab settings — not applied

Description:

> Controlled-language writing skills and deterministic linters for technical prose. EN/RU/ES/DE/FR, MCP tools, baseline gates and write-time checks.

Topic candidates: `controlled-language`, `linter`, `writing-style`, `multilingual`, `mcp`, `python`, `documentation`.

Avatar candidate: `avatar.png` from the separate export package; editable source is `assets/brand/avatar.svg`.

Do not apply project settings until the pilot is reviewed. This MR does not rename the project, change visibility, update the live portfolio, alter a rulepack or modify the baseline.
