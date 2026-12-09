# AquaTap final report website

Project report, updated December 9, 2026, for ESE 5180 rubric 3.13.1–3.13.11. Static HTML, CSS and JavaScript; no dependencies or build step.

## Preview

From the repository root:

```text
python -m http.server 8792 --bind 127.0.0.1 --directory website
```

Open http://127.0.0.1:8792/. `index.html` is the product overview; `report.html` contains the retrospective, validation evidence, hardware photos, and CAD gallery.

## Content still needed

- A genuine demonstration video no longer than five minutes, including Memfault and/or AWS IoT. The two hardware photos from the pitch deck are already included.
- The report now includes four SRS and three HRS assessments from repository evidence. Remaining measurement gaps include full six-axis capture, assembled-device endurance, sonar range/accuracy, physical cue latency, sealing, mass, and mounted haptic perception. Keep partial conclusions explicit when no further measurements exist.
- Final release commit/version and confirmation of actual Demo Day outcomes.
- Team review of the retrospective and AI disclosure.

Update `report.html` when additional evidence is supplied. Do not relabel CAD or the browser illustration as physical evidence. Preserve the dated scope of historical measurements.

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

All heading eyebrow labels are removed from the site.

## December 9 validation evidence

The report assesses SRS-03, SRS-04, SRS-06, SRS-07, HRS-06, HRS-07, and HRS-08. It uses archived BLE/cloud screenshots, the November 16 IMU and power reports, the team-recorded 7.2.0 hardware baseline, and a fresh offline run of the existing tests (23 swim policy + 7 telemetry + 5 packet + 8 cross-language contract + 47 dashboard = 90 passing tests). No new hardware capture was performed.

`assets/evidence/validation/manifest.json` records the exact tested source commit, commands, scope, and file hashes. Copied images and JSON reports preserve their original bytes. The fleet screenshot visibly shows versions 7.0.0 and 6.0.0, so the report uses those displayed values rather than the README narrative claiming both are 7.0.0. The two conflicting power results are both retained; neither establishes the two-hour runtime requirement.

## Hardware and CAD galleries

The homepage features both original hardware photos from the deck and previews of the enclosure CAD. The report includes eight CAD views: the front assembly, open enclosure, cutaway, charging receiver, pivot assembly, side profile, pivot range, and dimensioned drawings. Each image opens at its original resolution; diagrams are displayed without cropping. `assets/cad/manifest.json` records the source path, dimensions, and SHA-256 hash of every copied view. All copies preserve the repository image bytes.

The submission checklist page and navigation links have been removed. Missing measurements remain identified in the validation sections, and the report retains a place for the demonstration video.
