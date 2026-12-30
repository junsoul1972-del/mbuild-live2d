"""3단계(선택): 얼굴에 시선·눈썹·입·표정 파츠를 더한다. cut.py 를 돌린 뒤에 쓴다.
python face.py <인물 폴더> <내보낸 폴더> [--draw-only] [--prompts]   재료 그림 4장(fx_*.png)을 나란히 그리고, 자른 파츠를 rig.json 에 더한다. 있는 그림은 건너뛴다."""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rigkit import *
import shutil
if len(sys.argv) < 3: sys.exit(__doc__)
D, OUT = sys.argv[1], os.path.abspath(sys.argv[2]); need(D, 'char.json', 'closed.png'); need(OUT, 'rig.json', 'head.webp', 'lid.webp'); os.chdir(D); C = json.load(open('char.json', encoding='utf8')); rig = json.load(open(OUT + '/rig.json', encoding='utf8')); J = rig['joints']; W, H = rig['size']; E = C.get('expr', {})
BASE = ("Use the image generation tool in EDIT mode on the attached image, a close-up of an anime illustration character's bare face layer (hair is on another layer, so it is missing on purpose: do not add any; the ragged outline of the skin is also on purpose, keep it). This is a registered part for a Live2D style rig: everything you are not told to change "
        "must stay at its EXACT original pixel position, scale, tilt, colours, line work and soft painted style. The head is tilted: keep the same tilt. Do not re-center, crop, zoom, straighten or restyle. Square image, same framing.\n")
DRAW = dict(
    blank="Change ONLY these: (1) remove both eyebrows completely, leaving clean smooth forehead and eyelid skin; (2) remove the mouth and lips completely, leaving clean smooth skin of the same tone; (3) inside both eyes remove the irises, pupils and highlights, leaving empty soft off-white eye whites with the same shadow under the upper lid. The eyelashes, eyelid lines, eye outline, nose and face outline stay exactly identical.",
    talk="Change ONLY the mouth: naturally opened while speaking a soft 'ah'. Small elegant anime mouth, thin lip line, dark warm wine-red interior with a simple tongue shape and a hint of upper teeth, at the same position and same tilt as the present mouth and about as wide. The jaw does not move. Eyes and eyebrows stay exactly identical.",
    joy="Change ONLY the eyes and the mouth: both eyes closed in a happy smile, each a single upward-curved arc of lashes (like ^ ^ but soft and round) with clean eyelid skin and no iris; the mouth " + E.get('joy', 'a wide, elegant, delighted open smile with raised corners, upper teeth visible') + ", at the same position and tilt. Eyebrows stay exactly identical.",
    cold="Change ONLY the mouth: " + E.get('cold', 'closed, displeased, a small thin line with both corners turned down') + ", at the same position and tilt as the present mouth. Eyes and eyebrows stay exactly identical.")
FX = ('lidlow', 'white', 'irisL', 'irisR', 'mouth', 'talk', 'joy', 'cold', 'eyejoy', 'browL', 'browR', 'tip'); keep = 'fx_head.webp'
if any(p['name'] in FX for p in rig['parts']): rig['parts'] = [p for p in rig['parts'] if p['name'] not in FX]; shutil.copy(keep, OUT + '/head.webp'); shutil.copy('fx_lid.webp', OUT + '/lid.webp'); os.path.exists('fx_hair.webp') and shutil.copy('fx_hair.webp', OUT + '/hair.webp'); rig['parts'] = [json.load(open(f"fx_{p['name']}.json")) if p['name'] in ('head', 'lid') else p for p in rig['parts']]   # 다시 돌릴 때는 처음 얼굴에서 시작한다
else: [(shutil.copy(f'{OUT}/{n}.webp', f'fx_{n}.webp'), json.dump(next(p for p in rig['parts'] if p['name'] == n), open(f'fx_{n}.json', 'w'))) for n in ('head', 'lid', 'hair') if any(p['name'] == n for p in rig['parts'])]
Z = 1200; r = round(J['faceHalf'] * 1.45); bx = [round(J['face'][0] - r), round(J['face'][1] - r), 2 * r]; h = next(p for p in rig['parts'] if p['name'] == 'head'); x, y, w, h_ = h['rect']
im = Image.open(OUT + '/head.webp').convert('RGBA'); s = im.width / w; c = Image.new('RGBA', im.size, (*C.get('flat', [210, 210, 210]), 255)); c.alpha_composite(im)
crop = Image.new('RGB', (round(bx[2] * s),) * 2, tuple(C.get('flat', [210, 210, 210]))); crop.paste(c.convert('RGB'), (round((x - bx[0]) * s), round((y - bx[1]) * s))); crop.resize((Z, Z), Image.LANCZOS).save('fx_src.png')
if '--no-draw' not in sys.argv: draw_all([('fx_' + n, 'fx_src.png', BASE + t) for n, t in DRAW.items() if not os.path.exists(f'fx_{n}.png')], 4)
if '--draw-only' in sys.argv: sys.exit()

# ── 자르기. 얼굴 확대본(Z×Z)에서 재고, 원화 좌표로 돌려 저장한다
h = next(p for p in rig['parts'] if p['name'] == 'head'); x, y, w, h_ = h['rect']; im = Image.open(OUT + '/head.webp').convert('RGBA'); s = im.width / w; f = Z / bx[2]; YY, XX = np.mgrid[0:Z, 0:Z]
ell = lambda n: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * round(n) + 1,) * 2); dil = lambda m, n: cv2.dilate(m.astype(np.uint8), ell(n)) > 0; ero = lambda m, n: cv2.erode(m.astype(np.uint8), ell(n)) > 0; soft = lambda m, k: cv2.GaussianBlur(m.astype(np.float32), (0, 0), k)
big = lambda a: cv2.resize(a, (Z, Z), interpolation=cv2.INTER_CUBIC); pad = np.zeros((round(bx[2] * s),) * 2, np.float32); ha = np.asarray(im)[..., 3].astype(np.float32) / 255; oy, ox = round((y - bx[1]) * s), round((x - bx[0]) * s)
def window(a, full):   # 머리 파츠와 얼굴 확대본이 겹치는 창
    y0, x0 = max(0, oy), max(0, ox); y1, x1 = min(full.shape[0], oy + a.shape[0]), min(full.shape[1], ox + a.shape[1]); return (slice(y0, y1), slice(x0, x1)), (slice(y0 - oy, y1 - oy), slice(x0 - ox, x1 - ox))
A_, B_ = window(ha, pad); pad[A_] = ha[B_]; HA = big(pad).clip(0, 1); src = L('fx_src.png')
def load(n):
    a = L(f'fx_{n}.png'); a = cv2.resize(a, (Z, Z), interpolation=cv2.INTER_LANCZOS4) if a.shape[0] != Z else a; g = lambda i: soft(i.mean(2), 2); same = (abs(a - src).max(2) < 40).astype(np.float32); (dx, dy), _ = cv2.phaseCorrelate(g(src) * same, g(a) * same)
    if .4 < np.hypot(dx, dy) < 25: a = cv2.warpAffine(a, np.float32([[1, 0, -dx], [0, 1, -dy]]), (Z, Z), borderMode=cv2.BORDER_REPLICATE)
    print(f'{n}: 어긋남 {np.hypot(dx, dy) / f:.2f}px(원화), 그대로인 곳의 색 차이 {np.median(abs(a - src).max(2)[same > 0]):.0f}'); return a
need('.', *(f'fx_{n}.png' for n in DRAW)); G = {n: load(n) for n in DRAW}
if len(J['lid']['open']) < 8: sys.exit('두 눈을 찾지 못해 얼굴 파츠를 만들 수 없습니다. 앞머리나 안대가 눈을 가린 얼굴은 아직 지원하지 않습니다.')
lo = np.array(J['lid']['open']); ld = (np.array(J['lid']['closed']) + lo) / 2; mid = lo[:, 0].mean(); P0 = [(ld[m].mean(0) - bx[:2]) * f for m in (lo[:, 0] < mid, lo[:, 0] >= mid)]; tilt = float(np.arctan2(*(P0[1] - P0[0])[::-1])); ct, st = np.cos(tilt), np.sin(tilt)
uv = lambda c: ((XX - c[0]) * ct + (YY - c[1]) * st, -(XX - c[0]) * st + (YY - c[1]) * ct)      # 얼굴 기울기에 맞춘 좌표: u 는 눈과 눈을 잇는 쪽, v 는 턱 쪽
gap = np.hypot(*(P0[1] - P0[0])); U, V = uv((P0[0] + P0[1]) / 2); real = lambda p: [round(float(bx[0] + p[0] / f), 2), round(float(bx[1] + p[1] / f), 2)]
def blobs(m, least):
    n, l, t, c = cv2.connectedComponentsWithStats(m.astype(np.uint8)); return [(l == i, t[i], c[i]) for i in range(1, n) if t[i, 4] > least]
def match(a, m):   # 바꾼 자리 m 의 둘레에서 원화와 색을 맞춘다
    o = (dil(m, 5 * f) & ~dil(m, .8 * f) & (HA > .95) & (abs(a - src).max(2) < 40)).astype(np.float32); rt = np.log((src + 8) / (a + 8)).clip(-.3, .3); return ((a + 8) * np.exp(soft3(rt * o[..., None], 3 * f) / (soft(o, 3 * f)[..., None] + .01)) - 8).clip(0, 255)
soft3 = lambda a, k: cv2.GaussianBlur(a.astype(np.float32), (0, 0), k)
d = soft(abs(G['blank'] - src).max(2), 1.2); eyes, holes = [], np.zeros((Z, Z), bool); rig['parts'] = [p for p in rig['parts']]; new = {}
white = src.copy(); wa = np.zeros((Z, Z), np.float32)
for i, c in enumerate(P0):
    u, v = uv(c); b = soft3(G['blank'], 1); hsv = b.max(2) - b.min(2); area = (abs(u) < gap * .3) & (abs(v) < gap * .22); seed = blobs(cv2.morphologyEx((area & (d > 34)).astype(np.uint8), cv2.MORPH_OPEN, ell(6)), 50); who = '왼쪽' if i == 0 else '오른쪽'
    if not seed: sys.exit(f'그림의 {who} 눈에서 지워진 눈동자를 찾지 못했습니다. fx_blank.png 에서 두 눈이 흰자만 남았는지 보고, 아니면 그 그림만 지우고 다시 실행하세요.')
    seed = max(seed, key=lambda t: t[1][4])[0]   # 원화와 비교해 지워진 눈동자 자리. 피부가 아주 밝으면 살도 흰자처럼 보이므로 이 자리와 겹치는 덩어리만 흰자다
    q = []; tint_ = max(26, float(np.median(hsv[seed])) + 9)   # 흰자색은 그림마다 달라 지워진 눈동자 자리에서 잰다(따뜻한 그림은 흰자도 분홍빛)
    for lim in tint_ - np.array([0, 4, 8, 12, 15]):   # 흰자가 살과 이어져 버리면 기준을 조인다
        q = [t for t in blobs(ero(area & (b.mean(2) > 150) & (hsv < lim), 2), 60 * f) if (t[0] & seed).sum() > .3 * seed.sum()]
        if q and max(t[1][4] for t in q) < 5 * seed.sum(): break
    if not q: sys.exit(f'그림의 {who} 눈에서 흰자를 찾지 못했습니다. fx_blank.png 를 보고, 눈이 이상하면 그 그림만 지우고 다시 실행하세요.')
    o = max(q, key=lambda t: (t[0] & seed).sum())[0]; o = dil(o, 2); o = cv2.morphologyEx(o.astype(np.uint8), cv2.MORPH_CLOSE, ell(8)) > 0
    k = cv2.morphologyEx((o & (d > 34)).astype(np.uint8), cv2.MORPH_OPEN, ell(6)); k = max(blobs(k > 0, 50), key=lambda t: t[1][4])[0]; un, vn = u[k], v[k]; rows = np.arange(int(vn.min()), int(vn.max()) + 1, 3); wd = [(np.ptp(un[abs(vn - r_) < 2]) if (abs(vn - r_) < 2).any() else 0, r_) for r_ in rows]; wide = max(wd)[0]; vs = np.median([r_ for w0, r_ in wd if w0 > wide * .95]); us = np.median([un[abs(vn - r_) < 2].mean() for w0, r_ in wd if w0 > wide * .8])
    disc = ((u - us) / (wide * .5)) ** 2 + ((v - vs) / (wide * .56)) ** 2; vis = o & (disc < 1.06); rgb = bleed(src, (vis & ero(o, 3)).astype(np.float32), .5); rgb = rgb * (1 - soft(~vis, 2)[..., None]) + soft3(rgb, 3) * soft(~vis, 2)[..., None]   # 눈꺼풀에 가린 눈동자 위아래를 이어 그린다
    new['iris' + 'LR'[i]] = (rgb, soft(disc < 1, 1.6)); ring = o & ~dil(disc < 1, 5); gn = np.median(src[ring], 0) / np.median(G['blank'][ring], 0) if ring.sum() > 200 else np.ones(3)
    near = soft(dil(disc < 1, 6), 3)[..., None]; pl = bleed(G['blank'] * gn, ero(o, 2).astype(np.float32), .5); outw = bleed(src, (o & ~dil(disc < 1, 4)).astype(np.float32), .5); m = dil(o, 9); t_ = (pl * near + src * (1 - near)); t_ = np.where(ero(o, 2)[..., None], t_, pl); white = np.where(m[..., None], t_, white); wa = np.maximum(wa, soft(dil(o, 7), 1.5)); holes |= ero(o, 1)
    cc = c + np.array([us * ct - vs * st, us * st + vs * ct]); eyes.append(dict(c=real(cc), r=round(float(wide / 2 / f), 2))); print(f"눈 {'LR'[i]}: 눈동자 지름 {wide / f:.1f}px, 눈구멍 {np.ptp(u[o]) / f:.1f}×{np.ptp(v[o]) / f:.1f}px")
new['white'] = (white, wa)
# 눈썹과 입: 지운 그림과 다른 만큼이 파츠
def matte(a, base, m):
    df = soft(abs(a - base).max(2), .8); k = smo(7, 26, df) * soft(dil(m, 2.5 * f), 4); solid = cv2.morphologyEx((df > 22).astype(np.uint8), cv2.MORPH_CLOSE, ell(2 * f)); cs, _ = cv2.findContours(solid * m.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE); fill = cv2.drawContours(np.zeros((Z, Z), np.uint8), [c for c in cs if cv2.contourArea(c) > 200], -1, 1, -1); k = np.maximum(k, soft(ero(fill, 2), 1.5))
    return (base + (a - base) / np.maximum(k, .15)[..., None]).clip(0, 255) * (k < .98)[..., None] + a * (k >= .98)[..., None], k
top_ = np.array(J['lid']['top']); free = np.zeros((Z, Z), bool)   # free: 속눈썹 위쪽. 눈썹은 여기에만 있다
for i in (0, 1): t_ = top_[(top_[:, 0] < mid) == (i == 0)]; free |= ((U < 0) == (i == 0)) & (YY < (np.interp(XX[0] / f + bx[0], t_[:, 0], t_[:, 1]) - bx[1])[None] * f - gap * .055)
brows = [max(blobs((d > 14) & free & (abs(U - sg * gap * .5) < gap * .42) & (V < -gap * .1) & (V > -gap * .75) & ~dil(wa > .1, 10), 150), key=lambda t: t[1][4])[0] for sg in (-1, 1)]; ms = lambda a, t: (soft(abs(a - src).max(2), 1.2) > t) & (abs(U) < gap * .6) & (V > gap * .35) & (V < gap * 1.35)
lips = max(blobs(cv2.morphologyEx(ms(G['blank'], 14).astype(np.uint8), cv2.MORPH_CLOSE, ell(2 * f)), 400), key=lambda t: t[1][4]); mouths = {n: max(blobs(cv2.morphologyEx((ms(G[n], 14) | lips[0]).astype(np.uint8), cv2.MORPH_CLOSE, ell(2 * f)), 400), key=lambda t: t[1][4])[0] for n in ('talk', 'joy', 'cold')}
wipe = dil(lips[0] | brows[0] | brows[1], 1.2 * f); base = match(G['blank'], wipe); sw = soft(wipe, 3)[..., None]; plain = src * (1 - sw) + base * sw
for i in (0, 1): c_, a_ = matte(src, plain, dil(brows[i], 2)); new['brow' + 'LR'[i]] = (c_, a_ * soft(free, 2))
new['mouth'] = matte(src, plain, lips[0]); [new.__setitem__(n, matte(match(G[n], m), plain, m)) for n, m in mouths.items()]
# 웃으며 감은 눈: 뜬 눈과 감은 눈꺼풀을 모두 덮는 조각
lp = next(p for p in rig['parts'] if p['name'] == 'lid'); li = Image.open(OUT + '/lid.webp').convert('RGBA'); lx, ly, lw, lh = lp['rect']; t = Image.new('L', (Z, Z)); t.paste(li.getchannel('A').resize((round(lw * f), round(lh * f)), Image.BICUBIC), (round((lx - bx[0]) * f), round((ly - bx[1]) * f))); la = np.asarray(t) > 20
ej = (la | ((soft(abs(G['joy'] - src).max(2), 1.2) > 14) & (abs(V) < gap * .42) & dil(la, 4 * f))); ej = cv2.morphologyEx(ej.astype(np.uint8), cv2.MORPH_CLOSE, ell(3 * f)) > 0; browm = np.maximum(new['browL'][1], new['browR'][1]); jb = np.where(dil(browm > .1, 4)[..., None], plain, match(G['joy'], ej)); new['eyejoy'] = (jb, soft(ero(ej, 1), 3) * soft(ero(HA > .97, 5), 2))
# 감은 눈꺼풀을 속눈썹 위(lid)와 그 아래 살(lidlow)로 나눈다. 반쯤 감았을 때 아래 살이 눈동자 위에 밝은 테두리로 비치지 않는다. 눈썹까지 번진 조각도 버린다
t = Image.new('RGBA', (Z, Z)); t.paste(li.resize((round(lw * f), round(lh * f)), Image.BICUBIC), (round((lx - bx[0]) * f), round((ly - bx[1]) * f))); t = np.asarray(t).astype(np.float32); lrgb = bleed(t[..., :3], (t[..., 3] > 200).astype(np.float32), .5); cut = np.zeros((Z, Z), np.float32); low = np.zeros((Z, Z), bool); cl = np.array(J['lid']['closed'])
for i, c in enumerate(P0):
    u, v = uv(c); q = (cl[(cl[:, 0] < mid) == (i == 0)] - bx[:2]) * f; o = np.polyfit(q[:, 0], q[:, 1], 2); side = (U < 0) == (i == 0); cut = np.maximum(cut, side * smo(-gap * .29, -gap * .23, v)); low |= side & (YY > np.polyval(o, XX))
skin_ = np.median(lrgb[(t[..., 3] > 200) & low].mean(1)); lash = soft(lrgb.mean(2) < skin_ * .86, 1.5) * low; la_ = t[..., 3] / 255 * cut; up_ = np.maximum(soft(~low, 2), np.clip(lash * 1.6, 0, 1)); new['lid'] = (lrgb, la_ * up_); new['lidlow'] = (cv2.medianBlur(np.where((lash > .1)[..., None], bleed(lrgb, ((lash < .02) & low & (la_ > .9)).astype(np.float32), .5), lrgb).clip(0, 255).astype(np.uint8), 9).astype(np.float32), la_ * soft(dil(low, 4), 2))
# 얼굴 바탕: 눈썹·입을 지우고 눈에 구멍을 낸다
sz = pad.shape[0]; pk = cv2.resize(plain, (sz, sz), interpolation=cv2.INTER_AREA); mk = cv2.resize(sw[..., 0], (sz, sz), interpolation=cv2.INTER_AREA)[..., None]; hk = cv2.resize(soft(holes, 1.5), (sz, sz), interpolation=cv2.INTER_AREA); a = np.asarray(im).astype(np.float32).copy(); a[B_][..., :3] = a[B_][..., :3] * (1 - mk[A_]) + pk[A_] * mk[A_]; a[B_[0], B_[1], 3] *= 1 - hk[A_]
Image.fromarray(a.clip(0, 255).round().astype(np.uint8), 'RGBA').save(OUT + '/head.webp', quality=95, alpha_quality=98, exact=True, method=5)
# 앞머리 위로 삐져나온 속눈썹 끝: 머리카락 조각에서 떼어(tip) 눈을 감을 때 함께 사라지게 하고, 그 자리는 눈 감은 그림의 머리카락으로 채운다
if os.path.exists(OUT + '/tip.webp'): os.remove(OUT + '/tip.webp')
hp = next((p for p in rig['parts'] if p['name'] == 'hair'), None)
if hp and os.path.exists('head_src.png'):
    hi = Image.open(OUT + '/hair.webp').convert('RGBA'); hx, hy, hw, hh = hp['rect']; HB = C['head']; q = np.asarray(hi).astype(np.float32).copy(); hs_ = hi.width / hw
    def spot(n): i_ = Image.open(n).convert('RGB'); k_ = i_.width / HB[2]; return np.asarray(i_.resize((hi.width, hi.height), Image.LANCZOS, box=((hx - HB[0]) * k_, (hy - HB[1]) * k_, (hx - HB[0] + hw) * k_, (hy - HB[1] + hh) * k_))).astype(np.float32)
    if hx >= HB[0] - 1 and hy >= HB[1] - 1 and hx + hw <= HB[0] + HB[2] + 1 and hy + hh <= HB[1] + HB[2] + 1:
        hx, hy = max(hx, HB[0]), max(hy, HB[1]); hw, hh = min(hw, HB[0] + HB[2] - hx), min(hh, HB[1] + HB[2] - hy); a0, a1 = spot('head_src.png'), spot('closed.png'); y_, x_ = np.mgrid[0:hi.height, 0:hi.width]; near = np.zeros(y_.shape, bool)
        for c in P0: X_, Y_ = (hx + x_ / hs_ - bx[0]) * f - c[0], (hy + y_ / hs_ - bx[1]) * f - c[1]; near |= (abs(X_ * ct + Y_ * st) < gap * .62) & (abs(-X_ * st + Y_ * ct) < gap * .3)
        ink = near & (q[..., 3] > 25) & (soft(a1.mean(2) - a0.mean(2), .7) > 22); ink = np.any([m for m, t_, _ in blobs(ink, 3 * hs_ * hs_)] or [np.zeros_like(ink)], axis=0); w_ = soft(dil(ink, 1.2 * hs_), .5 * hs_)
        if ink.any(): old_ = q.copy(); q[..., :3] = q[..., :3] * (1 - w_[..., None]) + a1 * w_[..., None]; Image.fromarray(q.clip(0, 255).round().astype(np.uint8), 'RGBA').save(OUT + '/hair.webp', quality=95, alpha_quality=98, exact=True, method=5); old_[..., 3] *= w_; Image.fromarray(old_.clip(0, 255).round().astype(np.uint8), 'RGBA').save(OUT + '/tip.webp', quality=95, alpha_quality=98, exact=True, method=5); print(f'앞머리 위 속눈썹 끝 {ink.sum() / hs_ ** 2:.0f}px 을 따로 뗌')
# ── 저장: 흰자·눈동자는 얼굴 뒤, 입·눈썹은 얼굴과 앞머리 사이
old, rig['parts'] = rig['parts'], []; M = bx[2] * 4; save = saver(OUT, rig, (W, H)); [save(n, cv2.resize(c.astype(np.float32), (M, M), interpolation=cv2.INTER_AREA), cv2.resize(a.astype(np.float32), (M, M), interpolation=cv2.INTER_AREA), (*bx[:2], bx[2], bx[2])) for n, (c, a) in new.items()]; N = {p['name']: p for p in rig['parts']}
rig['parts'] = [q for p in old for q in ([N['white'], N['irisL'], N['irisR'], p, N['mouth'], N['talk'], N['cold'], N['joy']] if p['name'] == 'head' else [N['lidlow'], N['lid'], N['eyejoy'], N['browL'], N['browR']] if p['name'] == 'lid' else [p, {**p, 'name': 'tip'}] if p['name'] == 'hair' and os.path.exists(OUT + '/tip.webp') else [p])]
# 눈썹이 앞머리에 많이 가렸으면 덜 움직인다. 머리카락 위에 비친 나머지 눈썹과 끊어져 보이지 않게
hv = np.zeros((Z, Z), np.float32)
if hp: t = Image.new('L', (Z, Z)); hx, hy, hw, hh = hp['rect']; t.paste(Image.open(OUT + '/hair.webp').convert('RGBA').getchannel('A').resize((round(hw * f), round(hh * f)), Image.BICUBIC), (round((hx - bx[0]) * f), round((hy - bx[1]) * f))); hv = np.asarray(t).astype(np.float32) / 255
hid_ = [float(hv[dil(m, 3 * f)].mean()) for m in brows]; print('눈썹이 앞머리에 가린 정도', [round(v, 2) for v in hid_])
cen = lambda m: real((XX[m].mean(), YY[m].mean())); J['expr'] = dict(tilt=round(tilt, 4), eyes=eyes, brows=[cen(m) for m in brows], room=round(float(1 - .7 * smo(.2, .45, np.float32(max(hid_)))), 2), mouth=cen(lips[0]), half=round(float(np.ptp(uv(P0[0])[0][lips[0]]) / 2 / f), 1)); json.dump(rig, open(OUT + '/rig.json', 'w'), indent=1)
# ── 검수판과 가만히 있을 때의 차이
def comp(*names):
    o = np.full((Z, Z, 3), C.get('flat', [210, 210, 210]), np.float32)
    for n in names:
        if n == 'head': g = np.zeros((sz, sz, 4), np.float32); g[A_] = a[B_]; g = big(g); c_, a_ = g[..., :3], (g[..., 3] / 255).clip(0, 1)
        else: c_, a_ = new[n]
        o = o * (1 - a_[..., None]) + c_ * a_[..., None]
    return o
rest = comp('white', 'irisL', 'irisR', 'head', 'mouth', 'browL', 'browR'); df = soft(abs(rest - src).max(2), 2) * ero(HA > .9, 6); print(f'얼굴이 원화와 다른 넓이(차이 34 넘음): {(df > 34).sum() / f / f:.1f}px, 평균 차이 {df[HA > .9].mean():.1f}')
Image.fromarray(np.vstack([np.hstack([src, rest]), np.hstack([comp('white', 'head'), comp('white', 'irisL', 'irisR', 'head', 'joy', 'eyejoy', 'browL', 'browR')])]).clip(0, 255).astype(np.uint8)).resize((1600, 1600), Image.LANCZOS).save('check_face.jpg', quality=92); print('축', J['expr'])
