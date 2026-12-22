# Homepage redesign 2026-12: what changed and how it measures

Approved design: `design/previews/homepage-2026-12/`. Design rules: `DESIGN.md` §10.

## Status of the PageSpeed 100 goal

**Not proven yet on a deployed URL, and only that counts.** Locally the homepage's performance median is 100 on mobile and 99 on
desktop (next section), with CPU multiplier 1; PageSpeed Insights slows the CPU 4x for mobile, which this laptop cannot reproduce.

| Blocker | Effect | Who |
|---|---|---|
| Live site is `noindex, nofollow` (`SEO_INDEXING_ENABLED` not active, `docs/SEO_INDEXING.md`) | SEO cannot reach 100 on any page; `is-crawlable` is the only failing SEO audit | Owner decision 2026-12-22: turn indexing on together with the release of this homepage |
| `/login` is `noindex` by design | Its SEO score stays below 100 even after indexing is opened | Accept, or change the rule |
| nginx serves CSS and JS uncompressed and without `Cache-Control`; responses were HTTP/1.1 | Slower scripts on mobile | Server configuration |
| Analytics consent panel appears only after JavaScript runs | It is the largest contentful paint on `/login` | Separate decision |

`/hu/privacy` and the other legal pages answer 404 until their texts are published, so they were not measured. The FAQ is a
homepage section, not a page of its own.

## Main-thread time: before and after, 2026-12-22

Before = `7724606f`, after = the commit that adds this section. Lighthouse 13.9.1, performance only, 7 runs each, one at a time, before and
after alternating, medians; no run was left out. Rendered pages from a static server (gzip for HTML only, like production). Mobile
runs with CPU multiplier 1, desktop runs with the desktop preset. Chromium ran with `--disable-renderer-accessibility` (see below).

| Page | Device | Version | Performance (all runs) | TBT | TBT range | FCP | LCP | CLS | BenchmarkIndex |
|---|---|---|---|---|---|---|---|---|---|
| `/hu/` | mobile | before | 100 (100 100 100 99 100 99 89) | 82 ms | 78–442 | 0.8 s | 1.4 s | 0 | 426 |
| `/hu/` | mobile | after | 100 (100 100 93 84 100 100 96) | 90 ms | 56–624 | 0.9 s | 1.5 s | 0 | 427 |
| `/hu/` | desktop | before | 95 (96 95 96 98 81 67 92) | 179 ms | 122–929 | 0.3 s | 0.4 s | 0 | 399 |
| `/hu/` | desktop | after | 99 (99 92 96 100 88 100 100) | 102 ms | 74–278 | 0.3 s | 0.4 s | 0 | 427 |
| `/en/` | mobile | before | 99 (99 99 97 99 100 100 94) | 119 ms | 78–285 | 0.9 s | 1.4 s | 0 | 434.5 |
| `/en/` | mobile | after | 100 (100 99 100 100 96 100 100) | 62 ms | 50–242 | 0.9 s | 1.4 s | 0 | 429 |
| `/en/` | desktop | before | 95 (96 95 75 98 97 83 94) | 180 ms | 131–606 | 0.3 s | 0.4 s | 0 | 431.5 |
| `/en/` | desktop | after | 99 (100 100 99 100 99 70 95) | 103 ms | 73–682 | 0.4 s | 0.4 s | 0 | 405.5 |

`/hu/` on mobile shows no measurable gain. The high outliers come from other load on the laptop. The longest script task, median over all
runs, fell from 144 to 73 ms on mobile and from 153 to 80 ms on desktop.

What the profile showed, largest first:

1. **A measuring error, not the page:** this desktop session sets `QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1`, so Chromium built the accessibility
   tree inside the first commit, about 250 ms on the main thread. The high TBT values in the older table below include it.
2. **Alpine start** (one task of 145 to 200 ms, with a forced layout). Now the header starts in its own task without a forced layout, and
   the price table and the FAQ start when they come near the screen or are first used (`components/staged-alpine.js`).
3. **Hero light and grid** (masked layers). Now one background; about a third less raster work.
4. **First layout and style** (roughly 100 ms each in the variant runs). Not changed. The letter-by-letter headline is not a cause: removing its
   animation did not help.

The look did not change: full-page pixel comparison of `/hu/` at 1440 and 390 px, day and night, differs only inside the hero and by at
most 3 of 255 per colour channel. The motion rules were not touched. What is left could only be cut visibly (a simpler hero or fewer elements in the
first view), so it was not done.

## Customer portal, Operator Console and Owner Admin with `console.css`

Compared in the browser with the PR base `d0714687`, signed in, same synthetic database: 54 pages at 1440 and 390 px, plus the
opened mobile menus. No difference caused by this change. What did show up: the free disk space figure on `/owner/system` (two
copies in different folders) and a 1 px text offset in two select labels in one full-page capture, where all 298 elements have identical computed styles
and boxes. Not opened: the DNS/Cloudflare pages (they call an outside service).

Existing bug, also on the base and not changed here: `/account/profile` logs `__ is not defined`, `$address is not defined` and
`$continueCheckout is not defined` in the browser console.

## Earlier measurements, 2026-12-22

These include the accessibility-tree error described above, so their TBT and performance values are too bad.


Lighthouse 13.9.1, one run each, one at a time. Host: a dual-core i5-4210U laptop with BenchmarkIndex about 200 to 430 (Lighthouse's 4x
mobile throttling assumes about 1500), so mobile runs used CPU multiplier 1. **Total blocking time and the performance score
move with the load on this laptop**; the BenchmarkIndex column shows how fast it was during the run. The keyless PageSpeed
Insights API answered 429 (quota).

New version, local PHP server behind a gzip proxy (Performance / Accessibility / Best Practices / SEO):

| Page | Device | Scores | FCP | LCP | TBT | CLS | BenchmarkIndex |
|---|---|---|---|---|---|---|---|
| `/hu/` | mobile | 78 / 100 / 100 / 69 | 1.1 s | 1.5 s | 880 ms | 0 | 248 |
| `/hu/` | mobile, performance only | 92 | 0.9 s | 1.6 s | 350 ms | – | 403 |
| `/hu/` | desktop | 81 / 100 / 100 / 69 | 0.4 s | 0.5 s | 420 ms | 0 | 433 |
| `/en/` | mobile | 72 / 100 / 100 / 69 | 1.3 s | 2.0 s | 1310 ms | 0 | 198 |
| `/en/` | desktop | 59 / 100 / 100 / 69 | 1.0 s | 1.4 s | 990 ms | 0 | 225 |
| `/hu/pricing` | mobile | 100 / 100 / 100 / 66 | 0.9 s | 0.9 s | 90 ms | 0 | 402 |
| `/hu/pricing` | desktop | 99 / 100 / 100 / 66 | 0.4 s | 0.4 s | 110 ms | 0 | 417 |
| `/login` | mobile | 98 / 100 / 100 / 66 | 0.7 s | 2.4 s | 70 ms | 0 | 417 |
| `/login` | desktop | 99 / 100 / 100 / 66 | 0.2 s | 0.2 s | 110 ms | 0 | 423 |

Live site before the change, same method (mobile): `/hu/` 76 and 86 in two runs / 97 / 100 / 63 (TBT 1150 and 520 ms),
`/hu/pricing` 99 / 99 / 100 / 63, `/login` 94 / 100 / 100 / 63. With the default 4x throttling the live homepage measured 68 (HU)
and 67 (EN).

## Main improvements

- The animated canvas in the hero is gone; motion uses transforms and opacity only.
- Public CSS is inlined; public pages load a small `marketing.js` instead of the console bundle.
- One 22 KB font file on the homepage, preloaded, with a size-matched fallback (no layout shift).
- WebP photos in three widths with fixed dimensions; all but the hero photo load lazily.
- Sections below the fold are not laid out until the first interaction. In comparable runs this took TBT from 710 to about 400 ms.
- Contrast and heading order fixed (accessibility 97 and 99 to 100).

## After the deploy

Measure `/hu/`, `/en/`, `/hu/pricing`, `/en/pricing` and `/login` with PageSpeed Insights, mobile and desktop, at least three runs each,
and record the median here. If the homepage is still below 100 on mobile, the remaining cost is first layout and style.

### First check on the live site, 2026-12-22

Lighthouse 13.6.0 from the same laptop, same method (mobile with CPU multiplier 1), **one or two runs each, so not the three-run median yet**;
the keyless PageSpeed Insights API still answered 429.

| Page | Device | Performance | Accessibility | Best Practices | SEO | LCP |
|---|---|---|---|---|---|---|
| `/hu/` | mobile | 96, 98 | 100 | 100 | 100 | 2.2 s, 2.1 s |
| `/hu/` | desktop | 100 | 100 | 100 | 100 | 0.6 s |
| `/en/` | mobile | 92 | 100 | 100 | 100 | 2.2 s |
| `/en/` | desktop | 99 | 100 | 100 | 100 | 0.6 s |
| `/hu/pricing` | mobile | 100 | 100 | 100 | 100 | 1.1 s |
| `/login` | mobile | 97 | 100 | 100 | 66 (`noindex` on purpose) | 2.5 s |

The first `/en/` mobile run gave no performance score (Lighthouse trace error `NO_NAVSTART`); the table shows the repeat.
