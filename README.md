# AquaTap final report website

Project report, updated December 9, 2026, for ESE 5180 rubric 3.13.1–3.13.11. Static HTML, CSS and JavaScript; no dependencies or build step.

## Preview

From the repository root:

```text
python -m http.server 8792 --bind 127.0.0.1 --directory website
```

Open http://127.0.0.1:8792/. `index.html` is the product overview, `report.html` is the retrospective, and `requirements.html` is the rubric/gap checklist.

## Content still needed

- A genuine demonstration video no longer than five minutes, including Memfault and/or AWS IoT. The two hardware photos from the pitch deck are already included.
- Quantified end-to-end proof for three SRS and three HRS requirements. The report distinguishes existing IMU bench evidence from unmeasured sonar/haptic/pool behavior.
- Final release commit/version and confirmation of actual Demo Day outcomes.
- Team review of the retrospective and AI disclosure.

Replace pending sections in `report.html` and update `requirements.html` when evidence is supplied. Do not relabel CAD or the browser illustration as physical evidence. Preserve the dated scope of historical measurements.

## Hosting

The live site is [https://ese5180.github.io/f26-t11-aquatap/](https://ese5180.github.io/f26-t11-aquatap/). GitHub Pages is configured to **Deploy from a branch**, using `gh-pages` and `/ (root)`. Source changes belong in `main:website/`; publish the contents of that directory, including `.nojekyll`, to the root of `gh-pages`. Wait for the Pages deployment to succeed and check the live URL. Publish only the website directory. The separate `.github/workflows/website-pages.yml` manual workflow is not used by this branch-publishing setup.

Use relative site links so the site works under `/f26-t11-aquatap/`. The GitHub Pages URL above is the course submission URL.

## Evidence provenance

`assets/evidence/imu-evidence.json` contains selected values from the real 2026-11-16 checkoff reports in `docs/evidence/hapimatic/imu-checkoff-1-20261116`. `motion-window.csv` contains the source transition rows for the plotted window; it is not synthetic data. Regenerate the plot and extracted summary with `python tools/build_website_evidence.py` (requires Matplotlib). The script reads repository evidence only and does not operate hardware.

The wordmark and favicon reuse the official dashboard assets. The A2 goggles render comes from the existing project artwork; the current enclosure render comes from `hardware/test_enclosure_refined/out/render_pod.png`. The A2 rendering is labeled as design imagery; the physical hardware photographs are presented separately. Existing A2 exploded artwork is retained as a source asset for future layout edits.

## Review

The site collects no visitor data and sends no forms. The interactive cue example is a visual illustration, not a sensor simulator or hardware-control UI. Reduced-motion and keyboard navigation are supported. The retrospective is based on project records; the team should confirm that it represents their experience.

## December 3 source updates

All 8 SRS and 9 HRS requirements are copied from the repository README, alongside its Model 2 updates. The selected validation cases continue to distinguish target values from measured performance.

The four portraits and roles come from slide 7 of [Aquatap Pitch Deck #2](https://docs.google.com/presentation/d/1FCIqwvK-6FbwvAkKHgU2zy_PrTNYoK4i0UN_AfPoGX8/edit); the physical hardware photos come from slide 9. Original image bytes are preserved. The Talal and Aktilek portraits use the same crop as the deck, applied with CSS. `assets/deck-media.json` records slide IDs, image descriptions, crop metadata, and SHA-256 hashes. The second hardware photo shows the assembled goggles on a bench, not exposed electronics.

All heading eyebrow labels were removed across the three pages. Rubric numbering remains in the checklist table.
