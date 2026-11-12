from PIL import Image, ImageDraw
import annotate as A
import os
os.makedirs('out2', exist_ok=True)
SPECS = {
 'p_hero': ('Concept A2 — sonar pod on pivot base',
            'No wall beacon: pod pings at 200 kHz and times the wall echo · ≈52 × 26 × 18 mm pod'),
 'p_under': ('A2 — underside', 'Base stays on the strap; pod turns on the hub · charging on the pod tail'),
 'p_worn': ('A2 — as worn, dialed 20° forward', 'Pivot axis is normal to the head: dial matches head carriage'),
 'p_exploded': ('A2 — exploded stack', 'Est. ~25 g assembled (target ≤ 40 g)'),
}
CAL = {
 'p_hero': [((410,615),(190,470),"12.5 mm TX/RX\nacoustic window",'l'),
            ((490,355),(300,300),"Tactile chevron\n+ dots",'l'),
            ((745,308),(900,230),"Status LED",'r'),
            ((818,622),(1000,470),"Index pointer",'r'),
            ((850,690),(1000,575),"Tactile detent ticks\n(10° steps, ±40°)",'r'),
            ((850,775),(1000,860),"Strap tunnel in base",'r')],
 'p_under': [((420,265),(220,190),"Pogo charging\n(pod tail)",'l'),
             ((390,490),(200,560),"Strap tunnel",'l'),
             ((700,330),(900,150),"Strap base (stays put)",'r'),
             ((925,720),(1080,620),"TX/RX window",'r')],
 'p_worn': [((330,470),(180,640),"Pod dialed\n20° forward",'l'),
            ((425,430),(580,250),"Detent scale on base",'r')],
 'p_exploded': [((700,150),(1010,250),"Top shell",'r'),
                ((610,350),(470,250),"PCB: nRF52840 + IMU,\nultrasonic TX/RX AFE\n(TUSS4470-class),\nhaptic driver, charger",'l'),
                ((875,375),(1010,400),"LRA haptic",'r'),
                ((720,495),(1010,505),"LiPo ~150 mAh",'r'),
                ((395,450),(240,370),"200 kHz TX/RX\npiezo transducer",'l'),
                ((310,520),(230,640),"Acoustic window\n+ O-ring",'l'),
                ((880,600),(1010,640),"Bottom shell",'r'),
                ((640,770),(450,880),"Pivot hub + detent\nring on strap base",'l')],
}
for k,(t,sub) in SPECS.items():
    im = Image.open(f'final2/{k}.png').convert('RGB')
    A.title(im, t, sub)
    for c in CAL[k]:
        A.callout(im, *c)
    im.save(f'out2/AquaTap_A2_{k[2:]}.png')
# pivot range composite
tiles = [Image.open(f'final2/p_top_{t}.png').convert('RGB') for t in (-30, 0, 30)]
W = 800
S = Image.new('RGB', (W*3, 800+150), (233, 236, 238))
for i, tl in enumerate(tiles):
    S.paste(tl, (i*W, 150))
d = ImageDraw.Draw(S)
d.text((40, 30), 'A2 — pivot range (top view)', fill=A.INK, font=A.font(A.FB, 40))
d.text((40, 88), 'Dial ±40° in 10° detents about the axis normal to the head · raised ticks let a swimmer set it by feel, IMU can report the actual aim',
       fill=A.SUB, font=A.font(A.F, 22))
for i, lab in enumerate(('−30°', '0° (neutral)', '+30°')):
    d.text((i*W + W//2, 150 + 760), lab, fill=A.TEAL, font=A.font(A.FB, 30), anchor='ms')
for i in (1, 2):
    d.line([(i*W, 160), (i*W, 940)], fill=(210, 214, 217), width=2)
S.save('out2/AquaTap_A2_pivot_range.png')
ks = ['hero','pivot_range','under','worn','exploded']
print(os.listdir('out2'))
