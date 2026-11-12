"""Add titles + callouts to final renders and build a contact sheet."""
from PIL import Image, ImageDraw, ImageFont
import os

F = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
FB = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
INK = (32, 38, 42)
SUB = (95, 104, 110)
TEAL = (14, 140, 147)


def font(p, s):
    try:
        return ImageFont.truetype(p, s)
    except Exception:
        return ImageFont.load_default()


def title(im, t, sub):
    d = ImageDraw.Draw(im)
    d.text((40, 32), t, fill=INK, font=font(FB, 34))
    d.text((40, 78), sub, fill=SUB, font=font(F, 21))
    d.text((im.width - 40, im.height - 34), 'AquaTap · concept render v0 · not to scale for mfg', fill=SUB,
           font=font(F, 16), anchor='rs')


def callout(im, xy_pt, xy_lbl, text, side='l'):
    d = ImageDraw.Draw(im)
    fnt = font(F, 19)
    x, y = xy_pt
    lx, ly = xy_lbl
    d.line([(x, y), (lx, ly)], fill=TEAL, width=2)
    d.ellipse([x - 5, y - 5, x + 5, y + 5], fill=TEAL)
    anchor = 'rm' if side == 'l' else 'lm'
    off = -8 if side == 'l' else 8
    lines = text.split('\n')
    for i, ln in enumerate(lines):
        d.text((lx + off, ly + (i - (len(lines) - 1) / 2) * 24), ln, fill=INK, font=fnt, anchor=anchor)


SPECS = {
    'a_hero': ('Concept A — Strap Pod', '≈50 × 24 × 12 mm · clips onto goggle strap at the temple · transducer leads'),
    'a_front_under': ('Concept A — nose and underside', 'Potted 200 kHz acoustic window · strap tunnel · sealed magnetic pogo charging'),
    'a_goggles': ('Concept A — as worn', 'Temple-mounted on the goggle strap · transducer points to the crown'),
    'a_exploded': ('Concept A — exploded stack', 'Est. ~20 g assembled (target ≤ 40 g)'),
}


def main():
    os.makedirs('out', exist_ok=True)
    outs = []
    for k, (t, sub) in SPECS.items():
        p = f'final/{k}.png'
        if not os.path.exists(p):
            continue
        im = Image.open(p).convert('RGB')
        title(im, t, sub)
        cal = CALLOUTS.get(k, [])
        for c in cal:
            callout(im, *c)
        o = f'out/{k}.png'
        im.save(o)
        outs.append(o)
    print(outs)


# callouts are set after viewing final renders (pixel coords at 1280x960)
CALLOUTS = {}

if __name__ == '__main__':
    import json, sys
    if os.path.exists('callouts.json'):
        CALLOUTS.update({k: [tuple(tuple(x) if isinstance(x, list) else x for x in c) for c in v]
                         for k, v in json.load(open('callouts.json')).items()})
    main()
