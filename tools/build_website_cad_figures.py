"""Make the website's black-and-white CAD figures from the enclosure drawing sheets.

Reads hardware/test_enclosure_refined/out/dimensioned_views.png and chest_mount_views.png (made by
drawing.py from the CAD model), turns the coloured fills white while keeping lines and text black, and
crops single views into website/assets/cad/fig-side.png, fig-front.png, fig-section.png and fig-chest.png.
The crop boxes match the current sheet layout; if drawing.py changes the layout, adjust them.

Usage, from the repository root:  python tools/build_website_cad_figures.py
"""
import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.image as mpimg

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "hardware", "test_enclosure_refined", "out")
OUT = os.path.join(ROOT, "website", "assets", "cad")

# (output, sheet, x0, x1, y0, y1) in sheet pixels
CROPS = [("fig-side.png", "dimensioned_views.png", 83, 788, 34, 613),
         ("fig-front.png", "dimensioned_views.png", 919, 1767, 34, 613),
         ("fig-section.png", "dimensioned_views.png", 920, 1936, 772, 1306),
         ("fig-chest.png", "chest_mount_views.png", 56, 1364, 44, 663)]


def black_and_white(path):
    a = mpimg.imread(path)[..., :3]
    lum = 0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]
    return np.clip((lum - 0.25) / (0.70 - 0.25), 0, 1)        # fills -> white, lines and text -> black


def bands(mask, min_gap):
    idx = np.flatnonzero(mask)
    runs, start, prev = [], idx[0], idx[0]
    for i in idx[1:]:
        if i - prev > min_gap:
            runs.append((start, prev))
            start = i
        prev = i
    runs.append((start, prev))
    return runs


def crop(img, x0, x1, y0, y1, pad=12):
    """Trim to the ink, dropping the view title (the first short band of text)."""
    sub = img[y0:y1, x0:x1]
    ink = sub < 0.6
    rows = bands(ink.any(axis=1), 6)
    if len(rows) > 1 and rows[0][1] - rows[0][0] < 40:
        rows = rows[1:]
    r0, r1 = rows[0][0], rows[-1][1]
    cols = np.flatnonzero(ink[r0:r1 + 1].any(axis=0))
    out = np.ones((r1 - r0 + 1 + 2 * pad, cols[-1] - cols[0] + 1 + 2 * pad))
    out[pad:-pad, pad:-pad] = sub[r0:r1 + 1, cols[0]:cols[-1] + 1]
    return out


def main():
    sheets = {}
    for name, sheet, x0, x1, y0, y1 in CROPS:
        if sheet not in sheets:
            sheets[sheet] = black_and_white(os.path.join(SRC, sheet))
        fig = crop(sheets[sheet], x0, x1, y0, y1)
        mpimg.imsave(os.path.join(OUT, name), np.dstack([fig] * 3), vmin=0, vmax=1)
        print(f"wrote {name} ({fig.shape[1]} x {fig.shape[0]})")


if __name__ == "__main__":
    main()
