# AquaTap final report website

First draft for ESE 5180 rubric 3.13.1–3.13.11. Static HTML, CSS and JavaScript; no dependencies or build step.

## Preview

From the repository root:

```text
python -m http.server 8792 --bind 127.0.0.1 --directory website
```

Open http://127.0.0.1:8792/. `index.html` is the product overview, `report.html` is the retrospective, and `requirements.html` is the rubric/gap checklist.

## Content still needed

- Final hardware photos and a genuine demonstration video no longer than five minutes, including Memfault and/or AWS IoT.
- Quantified end-to-end proof for three SRS and three HRS requirements. The draft distinguishes existing IMU bench evidence from unmeasured sonar/haptic/pool behavior.
- Final release commit/version and confirmation of actual Demo Day outcomes.
- Team review of the retrospective and AI disclosure.

Replace pending sections in `report.html` and update `requirements.html` when evidence is supplied. Do not relabel CAD or the browser illustration as physical evidence. Preserve the dated scope of historical measurements.

## Hosting

The course requires GitHub Pages from this repository. `.github/workflows/website-pages.yml` is manual and runs only on `main`, so a draft branch or merge does not publish by itself. After review, enable GitHub Actions in Settings → Pages, run **Publish AquaTap report**, verify the URL returned by GitHub and add it to the report. Only `website/` is uploaded, not firmware, logs, or private keys.

Use relative site links so the site works under `/f26-t11-aquatap/`. The private preview in Sites is a review convenience, not the course submission.

## Evidence provenance

`assets/evidence/imu-evidence.json` contains selected values from the real 2026-11-16 checkoff reports in `docs/evidence/hapimatic/imu-checkoff-1-20261116`. `motion-window.csv` contains the source transition rows for the plotted window; it is not synthetic data. Regenerate the plot and extracted summary with `python tools/build_website_evidence.py` (requires Matplotlib). The script reads repository evidence only and does not operate hardware.

The wordmark and favicon reuse the official dashboard assets. The A2 goggles render comes from the existing project artwork; the current enclosure render comes from `hardware/test_enclosure_refined/out/render_pod.png`. Both are labeled CAD/concept imagery. Existing A2 exploded artwork is retained as a source asset for future layout edits.

## Draft review

The site collects no visitor data and sends no forms. The interactive cue example is a visual illustration, not a sensor simulator or hardware-control UI. Reduced-motion and keyboard navigation are supported. The retrospective is proposed text based on project records and needs team confirmation.
