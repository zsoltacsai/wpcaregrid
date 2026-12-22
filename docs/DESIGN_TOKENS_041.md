# Direction 04.1 design tokens

Source of truth: `resources/css/tokens/direction-041.css` (values only, on `:root`).
Component rules live in `resources/css/m16-dashboard-041.css` (Customer Dashboard) and reference tokens by name.
The homepage layer that first used them (`m16-direction-041.css`) was removed with the 2026-12 homepage redesign; the
homepage now uses the tokens in `resources/css/app.css` (`DESIGN.md` §10). Its tint and dark-section tokens are unused today.

## Naming

| Group | Tokens |
|---|---|
| Text and surfaces | `--m16-ink`, `-graphite`, `-muted`, `-paper`, `-paper-deep`, `-surface`, `-on-dark`, `-on-dark-muted` |
| Brand greens | `--m16-teal`, `-teal-deep`, `-mint`, `-mint-soft`, `-green-ink`, `-mint-on-dark` |
| Dark section | `--m16-surface-dark`, `-surface-dark-mid`, `-surface-dark-end` |
| Pricing tint | `--m16-tint-start`, `-tint-mid`, `-tint-end` |
| Lines | `--m16-line`, `-line-action`, `-line-card`, `-line-tint`, `-line-dark` |
| Shape, elevation, type | `--m16-radius-*`, `--m16-shadow-*`, `--m16-font-*` |

## Rules

- Add a new colour as a token first; no raw hex in `m16-dashboard-041.css` (enforced by `tests/js/design-tokens.test.js`).
- Tokens are scope-free, so any page can consume them.
- Text pairs verified for WCAG AA: muted on paper 5.48:1, teal on paper 4.98:1, green-ink on paper 6.08:1, on-dark-muted on surface-dark 10.38:1, mint-on-dark on surface-dark 9.68:1.
- Token values were introduced without changing the rendered homepage (see the PR for the verification method).
