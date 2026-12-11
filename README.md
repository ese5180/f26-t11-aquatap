# AquaTap final report website

The ESE 5180 final report (manual section 3.13) as a single page, `index.html`, built on the
[Academic Project Page Template](https://github.com/eliahuhorwitz/Academic-project-page-template).
It is static HTML, CSS and JavaScript with no build step and no requests to other sites.

Live site: [https://ese5180.github.io/f26-t11-aquatap/](https://ese5180.github.io/f26-t11-aquatap/)

## Files

| Path | What it is |
| --- | --- |
| `index.html` | The whole report |
| `report.html` | Redirects old links (including their `#section` anchors) to `index.html` |
| `static/css/bulma.min.css`, `bulma-carousel.min.css`, `index.css` | The template's styles, unchanged |
| `static/js/bulma-carousel.min.js` | The template's carousel, unchanged |
| `static/css/aquatap.css`, `static/js/site.js` | Our additions: system fonts, tables, team photos, carousel setup without jQuery |
| `assets/` | Photos, CAD renders, team portraits and the validation evidence the page links to |

The template's footer credit and its CC BY-SA 4.0 license line must stay in the footer.

## Where each manual item is

| Manual item | Section id |
| --- | --- |
| 3.13.1 Website URL | listed in the repository README |
| 3.13.2 What went well | `#successes` |
| 3.13.3 What didn't go well | `#challenges` |
| 3.13.4 Development approach | `#approach` |
| 3.13.5 System design changes (wireless, sensors, market) | `#design-changes` |
| Evidence of the product working | `#status`, `#validation` (`#software`, `#hardware`), `#updates`, `#fleet`, `#bench` |
| 3.13.6 Hardware images | `#media`, `#cad` |
| 3.13.7 Video (5 minutes or less) | `#demo-video` (**placeholder until the video exists**) |
| 3.13.8 Source code | `#source` |
| 3.13.9 AI disclosure | `#ai` |

The page also carries the rest of the project documentation: concept, market and stakeholders (`#concept`), system design and
the wireless choice (`#system`), secure updates (`#updates`), fleet management (`#fleet`), security (`#security`) and
closed-loop development (`#bench`).

## Still needed

- The demonstration video. Replace the placeholder in `#demo-video`; the HTML comment there shows a YouTube embed.
- Team review of the retrospective (`#successes` to `#design-changes`) and the AI disclosure (`#ai`).
- Any new measurements (pool tests, mass, waterproofing, runtime). Update the status table and the requirement tables when they exist.

## Preview

From the repository root:

```text
python -m http.server 8792 --bind 127.0.0.1 --directory website
```

Then open http://127.0.0.1:8792/.

## Publishing

GitHub Pages deploys from the `gh-pages` branch, root folder. Source changes belong in `main:website/`. To publish, copy the
contents of `website/` (including `.nojekyll`) to the root of `gh-pages`, push, and check the live URL. The
`.github/workflows/website-pages.yml` workflow is not used. Use relative links so the site works under `/f26-t11-aquatap/`.

## Evidence provenance

- `assets/evidence/` holds copies of real recordings and test logs; `assets/evidence/validation/manifest.json` records the
  source commit, commands and file hashes. `imu-trace.svg` is plotted from the November 16 Saleae capture by
  `python tools/build_website_evidence.py`.
- `assets/cad/` holds renders of `hardware/test_enclosure_refined/`; `assets/cad/manifest.json` records each source file and hash.
  They are design renders, not photos. `assets/cad/fig-*.png` (Figures 1–4) are black-and-white crops of that folder's
  `out/dimensioned_views.png` and `out/chest_mount_views.png`, made by `python tools/build_website_cad_figures.py`.
- `assets/hardware/` holds the two photos of the assembled prototype, and `assets/team/` the portraits, both from the team's
  pitch deck (`assets/deck-media.json` records their hashes and crops).
- Results keep their original firmware versions and dates. Do not relabel CAD or test-only results as hardware measurements.
