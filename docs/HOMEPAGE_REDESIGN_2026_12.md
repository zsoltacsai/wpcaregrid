# Homepage redesign 2026-12: what changed and how it measures

Approved design: `design/previews/homepage-2026-12/`. Design rules: `DESIGN.md` §10.

## Status of the PageSpeed 100 goal

**Not proven yet.** The new version is not deployed, so there is no measurement on a deployed URL, and only that counts.
The numbers below are local and only show direction.

| Blocker | Effect | Who |
|---|---|---|
| Live site is `noindex, nofollow` (`SEO_INDEXING_ENABLED` not active, `docs/SEO_INDEXING.md`) | SEO cannot reach 100 on any page; `is-crawlable` is the only failing SEO audit | Owner decision, env |
| `/login` is `noindex` by design | Its SEO score stays below 100 even after indexing is opened | Accept, or change the rule |
| nginx serves CSS and JS uncompressed and without `Cache-Control`; responses were HTTP/1.1 | Slower scripts on mobile | Server configuration |
| Analytics consent panel appears only after JavaScript runs | It is the largest contentful paint on `/login` | Separate decision |

`/hu/privacy` and the other legal pages answer 404 until their texts are published, so they were not measured. The FAQ is a
homepage section, not a page of its own.

## Measurements, 2026-12-22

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
and record the median here. If the homepage is still below 100 on mobile, the remaining cost is first layout and the Alpine start.
