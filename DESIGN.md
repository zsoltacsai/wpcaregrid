# WP CareGrid — DESIGN.md

Design-system summary for humans and coding agents. It restates what already exists; it does not define new brand
rules. Sources of truth, in order: `design/brand/BRAND.md`, `design/brand/DESIGN_TOKENS.css`, the `@theme` block in
`resources/css/app.css`, the Blade components under `resources/views/components/`, and `CLAUDE.md` §3. If this file
and one of those disagree, the source wins and this file is wrong: fix it.

The public homepage is implemented. Do not redesign it casually. This file is for new pages, the customer portal,
the operator console, the owner admin and emails. The homepage has its own, wider rules: §10.

## 1. Visual theme

An experienced technical service, not an AI start-up. Calm, direct, factual, practical.

- Off-white page, dark navy text, white surfaces, thin borders, one muted-green accent.
- Real product UI (dashboards, status indicators, logs, technical data) instead of illustration.
- Specific information over marketing language. Never "AI-powered", "next-generation", "revolutionary".
- No fake testimonials, fake customer statistics or real customer domains in public demo UI.

Avoid: gradients, glassmorphism, neon, decorative blobs, 3D illustrations, stock photography, large radii, heavy or
decorative animation, emoji-style colourful icons. (Homepage only: some of these are allowed, see §10.)

## 2. Colour

Use the Tailwind theme names from `resources/css/app.css`, never raw hex in Blade.

| Role | Token | Value |
|---|---|---|
| Primary / headings / dark sections | `primary` | `#17212B` |
| Page background | `canvas` | `#F6F6F2` |
| Card / form surface | `surface` | `#FFFFFF` |
| Subtle fill (table header, neutral badge) | `subtle` | `#EEEFEA` |
| Body text | `ink` | `#27313A` |
| Secondary text | `muted` | `#66717A` |
| Border / strong border | `line` / `line-strong` | `#D9DDD8` / `#C3C9C3` |
| Accent (positive status, decoration) | `accent` | `#5B8C72` |
| Primary action fill (white text, AA) | `action`, `action-hover` | `#4F7D65`, `#3D6A53` |
| Accent text on light | `accent-ink`, `accent-soft` | `#3D6A53`, `#E6EFE9` |
| Warning | `warning`, `warning-ink`, `warning-soft` | `#C58A32`, `#85591A`, `#F7EDDC` |
| Danger | `danger`, `danger-ink`, `danger-soft` | `#C84735`, `#A13424`, `#F8E4E0` |
| Text on dark | `on-dark`, `on-dark-muted`, `dark-line` | `#F6F6F2`, `#A9B2BA`, `#2C3A47` |

Rules:

- Status colours are functional signals, never decoration: green healthy/success, amber attention, red critical.
- `-ink` shades exist only for contrast of small text (WCAG AA). They are not new brand colours.
- White text on the raw accent `#5B8C72` is only 3.9:1. Buttons use `action`.
- Unknown or unavailable is neutral, never green (see CLAUDE.md §18, §19, §32).
- Text on an `action` fill uses `on-action`, not `white`: it turns dark on the homepage at night.
- `teal`, `green`, `amber`, `blue`, `rose`, `navy` and their shades are homepage tokens (§10). Do not use them elsewhere.

## 3. Typography

- IBM Plex Sans for all interface text (400, 500, 600; 700 only for the "WP" in the logo wordmark).
- IBM Plex Mono only for technical metadata: timestamps, version numbers, IDs, logs, status codes. Never body text.
- Fonts are self-hosted through `@fontsource` (latin and latin-ext, so Hungarian characters render).
- Headings use `text-primary` and balanced wrapping. No oversized hero type that fills the viewport.

## 4. Components

Use the existing Blade components; do not recreate them with ad-hoc classes.

| Component | Use |
|---|---|
| `x-brand.logo`, `x-brand.icon` | Logo and mark. Never recreate, recolour, distort or add effects. |
| `x-ui.button` | `variant`: primary (green action), secondary, ghost, danger (restore), inverse-outline (on dark). `size`: sm, md, lg. |
| `x-ui.status-badge`, `x-ui.status-dot` | Status pill from an `App\Enums\Status` or a `tone` (positive, warning, danger, neutral). `variant="code"` for logs. |
| `x-ui.section`, `x-ui.container`, `x-ui.section-heading` | Page rhythm. `section` tone: canvas, surface; homepage only: navy, band, amber, blue. |
| `x-ui.icon-tile`, `x-ui.icon` | Simple line icons. |
| `x-sections.heading`, `x-sections.card`, `x-sections.photo` | Homepage only (§10). |
| `x-ui.demo-label` | Marks public demo data as demo. |

Logo files: `design/brand/logo/` (horizontal and stacked, light and dark), icons in `design/brand/icons/`. The
descriptor "WORDPRESS MAINTENANCE" only at sufficient sizes. No WordPress logo and no generic shield in the logo.

Cards and panels: white surface, 1px `line` border, `shadow-card`, radius 8 to 16 px. Tables: thin row borders,
`subtle` header, mono for IDs and timestamps. Forms: visible labels, clear error text, no placeholder-only labels.

## 5. Layout

- Centred 1200 px content column (`container-site`), gutter 16 / 24 / 32 px by breakpoint.
- Vertical rhythm through `x-ui.section` (`py-16 sm:py-20 lg:py-24`, or compact `py-12 lg:py-16`).
- Alternate canvas and surface sections; dark (`primary`) for the footer and console chrome. Homepage section colours: §10.
- Homepage order is fixed (CLAUDE.md §4). Update flow wording: `Backup → Update → Check → Functional test → Done`.

## 6. Depth and shape

- Radii: `sm` 8 px (buttons, inputs), `md` 12 px, `lg` 16 px (cards). Pills are fully rounded.
- Shadows: `shadow-card` (hairline), `shadow-raised` (popovers), `shadow-header` (sticky header). Nothing heavier.
- Borders carry most of the structure, shadows are secondary.

## 7. Do and don't

Do:
- Name what is true: "Backup verified", "Update successful", "Functional check passed", "License expired",
  "Security scan unavailable", "Customer action required".
- Show real states, timestamps and versions in mono.
- Keep Hungarian and English both complete (`lang/en`, `lang/hu`); never auto-translate content.
- Prices only from the one pricing source; never invent amounts or currencies.

Don't:
- Claim "100% secure", "guaranteed protection", "malware-free" or "fully automated recovery" without evidence.
- Show a health check as a functional check, or unknown as healthy.
- Put customer secrets, credentials, licence keys or real customer domains in UI, logs or demos.
- Use colour alone to convey status: always include text (and an icon or dot where it helps).

## 8. Responsive and accessibility

- Mobile first. Header keeps the horizontal logo where readable, the stacked or icon logo only when necessary.
- Tables get a horizontal scroll container or a stacked layout on small screens; no hidden critical data.
- Visible focus: 2 px outline in `accent-ink` (white on dark), 2 px offset. Never remove it.
- Contrast: WCAG AA for text; use `-ink` shades for small coloured text.
- Respect `prefers-reduced-motion`; smooth scrolling is the only global motion (homepage motion: §10).
- Touch targets at least 40 px (button `md` is 40 px high).

## 9. Prompt guide for agents

When you build or change UI in this repository:

1. Read `CLAUDE.md` (§3, §4, §32), then this file, then the component you intend to extend.
2. Reuse `x-ui.*` and `x-brand.*` components and the Tailwind theme tokens. Add a token or component only if none fits,
   and update this file in the same change.
3. Use Laravel, Blade, Tailwind and Alpine.js only where needed. No React, no new UI framework.
4. Check both locales and a narrow viewport. Run the existing tests and, for visual work, a browser check.
5. Do not touch the homepage structure, the pricing source or brand assets unless the task says so.

Short brief you can paste into a task: "Match the existing WP CareGrid look: off-white canvas, navy text, white
cards with thin borders, muted-green action buttons, IBM Plex Sans (Mono only for technical metadata), status shown
with text plus a coloured dot, no gradients or decoration. Use `x-ui.*` components and theme tokens."

## 10. Homepage-only rules

Owner decision of 2026-12-21, approved design: `design/previews/homepage-2026-12/`. **Everything in this section applies
to the public homepage only.** All other pages keep §1 to §9.

- **Colour by role:** teal = brand and process, green = action and verified, amber = attention and "why", blue =
  WooCommerce and development, rose = expired licence only. Values are tokens in `resources/css/app.css`; the
  `html[data-theme]` blocks there hold the day and night values. No raw hex in Blade (tested).
- **Day/night:** the layout sets `data-theme` on `<html>` (system preference first, then the visitor's choice, kept in the
  browser under `wp-caregrid.theme`). Night overrides the tokens, not the components.
- **Type:** Inter (`resources/fonts/inter-latin-hu-var.woff2`, one variable file with only the English and Hungarian
  characters, preloaded). New languages need a new subset. The logo keeps IBM Plex Sans.
- **Allowed here:** hero and band gradients, a faint grid, card hover lift, the three photos. No blur, no glass effect.
- **Motion:** hero letters 16 ms apart, 550/700 ms, `cubic-bezier(0.2, 0.75, 0.25, 1)`; headings word by word on scroll.
  All motion sits inside `prefers-reduced-motion: no-preference`; without JavaScript every text is visible
  (a `<noscript>` rule opens the FAQ answers and annual prices and hides controls marked `data-needs-js`).
- **Photos:** `x-sections.photo`, WebP in three widths with a JPEG fallback and fixed dimensions; only the hero photo loads
  eagerly. Sources and licences: `resources/images/home/CREDITS.md`. The footer credit must stay (CC BY 4.0).
- **Load order:** sections below the fold are not laid out until the first interaction (`html.hp-defer`,
  `resources/js/components/deferred-sections.js`). Links inside the page end this first, so they land exactly.
- **CSS and JS entries:** `home.css` (homepage), `marketing.css` (other public pages), `console.css` (portal, consoles,
  staff pages), all on top of `app.css`. Public CSS is inlined and public pages load `marketing.js`, not `app.js`. The
  `@source` lists in `home.css` and `marketing.css` name the views they scan: add a new public view there.
