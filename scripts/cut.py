"""2단계: 재료 그림으로 원화를 관절 파츠로 자르고 축을 잡는다.
python cut.py <인물 폴더> <내보낼 폴더>     → 파츠 *.webp · rig.json · bg.webp, 인물 폴더에 check_map.jpg · check_parts.jpg
자동으로 잡은 값은 char.json 으로 덮어쓴다: joints(축) · order(앞뒤) · add/sub(파츠별 다각형, 원화 좌표) · flows · swagger · sway"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rigkit import *
from prep import HEAD, FULL
from back import fill
if len(sys.argv) < 3: sys.exit(__doc__)
D, OUT = sys.argv[1], os.path.abspath(sys.argv[2]); need(D, 'char.json'); need(D, 'src.png', 'head_src.png', 'mask_full.png', 'mask_head.png', 'closed.png', 'face.png', 'map_head.png', *(['body.png', 'map_full.png'] if json.load(open(os.path.join(D, 'char.json'), encoding='utf8')).get('level') == 'full' else [])); os.chdir(D); os.makedirs(OUT, exist_ok=True)
C = json.load(open('char.json', encoding='utf8')); full = C.get('level') == 'full'; note = []; green = C.get('screen') == 'green'
if green: key = lambda im: np.clip(1 - (im[..., 1] - np.maximum(im[..., 0], im[..., 2]) - 12) / 100, 0, 1)      # 초록 바탕 → 투명
src = L('src.png'); H, W = src.shape[:2]; mk = np.asarray(Image.open('mask_full.png')).astype(np.float32) / 255
hs = L('head_src.png'); N = hs.shape[0]; HB = C['head']; K = N / HB[2]; mh = np.asarray(Image.open('mask_head.png')).astype(np.float32) / 255
Y, X = np.mgrid[0:N, 0:N]; YY, XX = np.mgrid[0:H, 0:W]; ell = lambda n: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * n + 1,) * 2)
dil = lambda m, n: cv2.dilate(m.astype(np.uint8), ell(n)) > 0; ero = lambda m, n: cv2.erode(m.astype(np.uint8), ell(n)) > 0; soft = lambda m, s=1.: cv2.GaussianBlur(m.astype(np.float32), (0, 0), s)

def fit(name, ref):
    """크기를 맞추고, 원화와 어긋났으면 옮겨 맞춘다"""
    a = L(name + '.png'); h, w = ref.shape[:2]
    if a.shape[:2] != (h, w): a = cv2.resize(a, (w, h), interpolation=cv2.INTER_LANCZOS4)
    g = lambda i: cv2.GaussianBlur(i.mean(2), (0, 0), 2).astype(np.float32); same = ero(abs(a - ref).max(2) < 90, 6); m = same.astype(np.float32); (dx, dy), _ = cv2.phaseCorrelate(g(ref) * m, g(a) * m)
    if .4 < np.hypot(dx, dy) < 12: a = cv2.warpAffine(a, np.float32([[1, 0, -dx], [0, 1, -dy]]), (w, h), borderMode=cv2.BORDER_REPLICATE)
    note.append(f'{name}: 어긋남 {np.hypot(dx, dy):.1f}px, 그대로인 곳의 색 차이 {np.median(abs(a - ref).max(2)[same]):.0f}'); return a

def segment(name, ref, mask, table, r):
    """색칠 지도 → 부위 번호. 윤곽을 마스크에 맞춰 옮긴 뒤, 확실한 안쪽만 믿고 경계는 원화의 선에서 다시 찾는다(watershed)"""
    a = L(name + '.png'); h, w = ref.shape[:2]; a = cv2.resize(a, (w, h), interpolation=cv2.INTER_AREA); fg = (mask > .5).astype(np.float32); M = np.eye(2, 3, dtype=np.float32)
    try: _, M = cv2.findTransformECC(soft(fg, 6), soft(a.max(2) > 70, 6), M, cv2.MOTION_AFFINE, (3, 60, 1e-5), None, 5)
    except cv2.error: note.append(name + ': 윤곽 맞추기 실패')
    a = cv2.warpAffine(a, M, (w, h), flags=cv2.INTER_NEAREST | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
    names = list(table); P = np.array([[int(v[i:i + 2], 16) for i in (0, 2, 4)] for v in table.values()] + [[0, 0, 0]], np.float32); d = np.linalg.norm(a[..., None, :] - P, axis=-1); lab = d.argmin(-1)
    note.append(f"{name}: 윤곽 겹침 {((lab < len(names)) & (fg > 0)).sum() / ((lab < len(names)) | (fg > 0)).sum():.3f}, 옮긴 거리 {np.hypot(M[0, 2] + (M[0, 0] - 1) * w / 2 + M[0, 1] * h / 2, M[1, 2] + (M[1, 1] - 1) * h / 2 + M[1, 0] * w / 2):.1f}px")
    mark = np.zeros((h, w), np.int32); mark[mask < .04] = len(names) + 1
    for i in range(len(names)):
        m = (lab == i) & (mask > .5) & (d[..., i] < 120); e = ero(m, r); n_, l_ = cv2.connectedComponents(m.astype(np.uint8)); lost = [j for j in range(1, n_) if not e[l_ == j].any() and (l_ == j).sum() > r * r * 3]; e |= np.isin(l_, lost) & ero(m, max(1, r // 3)); mark[e] = i + 1
    ws = cv2.watershed(cv2.GaussianBlur(ref, (0, 0), 1).clip(0, 255).astype(np.uint8)[..., ::-1].copy(), mark.copy()); ws[ws < 1] = 0; ws = cv2.dilate(ws.astype(np.uint8), np.ones((3, 3))) * (ws == 0) + ws * (ws > 0); out = {n: (ws == i + 1) & (mask > .02) for i, n in enumerate(names)}
    left = (mask > .3) & (ws == len(names) + 1)     # 배경으로 새어 나간 가장자리는 가까운 부위로
    dist = np.stack([cv2.distanceTransform((~out[n]).astype(np.uint8), cv2.DIST_L2, 5) if out[n].any() else np.full((h, w), 1e6, np.float32) for n in names]); near = dist.argmin(0)
    for i, n in enumerate(names): out[n] |= left & (near == i)
    for n in names:
        for p in C.get('add', {}).get(n, []) + []: q = poly_in(p, h, w); [out.__setitem__(m, out[m] & ~q) for m in names if m != n]; out[n] |= q & (mask > .02)
    return out

def wash(im, bg, n):
    """분홍 바탕 가까이의 분홍 물을 뺀다"""
    if green: return np.where((dil(bg > .3, n))[..., None], np.dstack([im[..., 0], np.minimum(im[..., 1], (im[..., 0] + im[..., 2]) / 2), im[..., 2]]), im)
    G = im[..., 1:2]; m = (np.minimum(im[..., 0], im[..., 2]) - im[..., 1] > 12) & dil(bg > .3, n); return np.where(m[..., None], np.concatenate([np.minimum(im[..., :1], G * 1.2), G, np.minimum(im[..., 2:], G * .95)], 2), im)
def poly_in(p, h, w):
    p = np.array(p, float)
    if h == N and w == N: p = (p - HB[:2]) * K
    return cv2.fillPoly(np.zeros((h, w), np.uint8), [p.round().astype(np.int32)], 1) > 0
def paste(a):
    o = np.zeros((H, W) + a.shape[2:], np.float32); o[HB[1]:HB[1] + HB[2], HB[0]:HB[0] + HB[2]] = cv2.resize(a, (HB[2], HB[2]), interpolation=cv2.INTER_AREA); return o
def shut(a, near, k): c = cv2.morphologyEx(a.astype(np.float32), cv2.MORPH_CLOSE, ell(k)); return np.where(near, np.maximum(a, c), a)
def lay(rgb, a, cover, n, fill=None):
    """파츠를 다른 파츠 밑으로 n칸 이어 그린다. 채움색은 테두리 빛이 아니라 안쪽 색(또는 fill 그림)"""
    c = bleed(rgb, a); _, b = under(c, a, np.clip(cover, 0, 1), n); b = shut(b, dil(b - a > .02, 5), 4); k = (np.clip(b - a, 0, 1) * (a < .9))[..., None]; deep = ero(a > .9, 3).astype(np.float32)
    f = fill if fill is not None else cv2.GaussianBlur(bleed(rgb, deep if deep.any() else a, .5), (0, 0), 2); return c * (1 - k) + f * k, b
def tidy(a, least):
    n_, l_, t_, _ = cv2.connectedComponentsWithStats((a > .3).astype(np.uint8)); return a * dil(np.isin(l_, [i for i in range(1, n_) if t_[i, 4] > least]), 2)

# ── 배경이 한 가지 색인 원화: 배경과 다른 곳은 인물, 배경과 똑같은 틈은 배경이다. 가는 머리카락이 점선처럼 끊기지 않는다
if C.get('flat'):
    def flat(im, m, k):
        d = cv2.GaussianBlur(abs(im - np.array(C['flat'], np.float32)).max(2), (0, 0), .5 * k); m = np.maximum(m, smo(12, 34, d) * dil(m > .5, round(6 * k)))
        gap = cv2.morphologyEx((d < 7).astype(np.uint8), cv2.MORPH_OPEN, ell(max(1, round(k)))); n_, l_, t_, _ = cv2.connectedComponentsWithStats(gap); return m * (1 - soft(np.isin(l_, [i for i in range(1, n_) if t_[i, 4] > 30 * k * k]), .4 * k))
    mk, mh = flat(src, mk, 1), flat(hs, mh, K)
    r_ = cv2.resize(L('map_head.png'), (N, N), interpolation=cv2.INTER_AREA); g_ = cv2.GaussianBlur(hs, (0, 0), K / 2); g_ = (abs(g_ - np.array(C['flat'], np.float32)).max(2) < 26) & (np.ptp(g_, axis=2) < 6) & (r_[..., 1] < 90) & ~((r_[..., 2] > 128) & (r_[..., 0] < 90))   # 머리카락 사이로 보이는 배경은 조금 밝거나 어두워도 색기가 없다
    n_, l_, t_, _ = cv2.connectedComponentsWithStats(cv2.morphologyEx(g_.astype(np.uint8), cv2.MORPH_OPEN, ell(round(K)))); mh = mh * (1 - soft(dil(np.isin(l_, [i for i in range(1, n_) if t_[i, 4] > 40 * K * K]), 1), .8))
# ── 윤곽 마스크가 빠뜨린 것 채우기
if C.get('trust'):   # 사슬·창대처럼 윤곽에서 통째로 빠진 것은 색칠 지도의 그 부위에서 가져온다
    a_ = cv2.resize(L('map_full.png'), (W, H), interpolation=cv2.INTER_AREA); M_ = np.eye(2, 3, dtype=np.float32); fg_ = (mk > .5).astype(np.float32); _, M_ = cv2.findTransformECC(soft(fg_, 6), soft(a_.max(2) > 70, 6), M_, cv2.MOTION_AFFINE, (3, 60, 1e-5), None, 5); a_ = cv2.warpAffine(a_, M_, (W, H), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)
    far_ = ~dil(mk > .3, 2)
    for n in C['trust']: mk = np.maximum(mk, far_ * soft(np.linalg.norm(a_ - [int(FULL[n][i:i + 2], 16) for i in (0, 2, 4)], axis=2) < 70, .7))
mf_ = cv2.resize(mk[HB[1]:HB[1] + HB[2], HB[0]:HB[0] + HB[2]], (N, N), interpolation=cv2.INTER_CUBIC).clip(0, 1); r_ = cv2.resize(L('map_head.png'), (N, N), interpolation=cv2.INTER_AREA); hz_ = dil((r_[..., 0] > 128) | (r_[..., 1] > 128), round(K * 5)); lost_ = (mf_ > .9) & (mh < .1) & ~hz_
if lost_.sum() > K * K * 60: mh = np.where(hz_ & ~sum((cv2.fillPoly(np.zeros((N, N), np.uint8), [((np.array(p_, float) - HB[:2]) * K).round().astype(np.int32)], 1) for p_ in C.get('add', {}).get('body', [])), np.zeros((N, N), np.uint8)).astype(bool), np.where(ero(r_[..., 2] > 128, 2) & (r_[..., 0] < 90) & (r_[..., 1] < 90), np.maximum(mh, mf_), mh), np.maximum(mh, mf_)); note.append('머리 확대본이 놓친 옷을 전신 윤곽으로 채움')

# ── 머리: 부위 나누기
S = segment('map_head', hs, mh, HEAD, max(3, round(K * 2)))
cy_ = np.where(S['face'] | S['eye'])[0]; low_ = np.quantile(cy_, .998) + .1 * np.ptp(cy_); n_, l_, t_, _ = cv2.connectedComponentsWithStats(S['gear'].astype(np.uint8)); brooch = np.isin(l_, [i for i in range(1, n_) if t_[i, 1] > low_]); S['gear'] &= ~brooch; S['body'] |= brooch   # 턱보다 아래에서 시작하는 장식(단추·브로치)은 머리가 아니라 옷이다
h_ = S['bangs'] | S['side']; ink = h_ & dil(S['body'], round(K * 2)) & (hs.mean(2) < np.median(hs.mean(2)[ero(h_, round(K * 2))]) * .55); S['body'] |= ink; S['bangs'] &= ~ink; S['side'] &= ~ink   # 머리카락과 맞닿은 옷의 외곽선은 옷에 남긴다
face, closed = fit('face', hs), fit('closed', hs); kf = key(face); mg = 1 - kf
face = wash(face, mg, round(K * 5))
vis = S['face'] | S['eye'] | S['gear']; hair = S['bangs'] | S['side']; df = soft(abs(hs - face).max(2), K / 4)
if C.get('strays'):   # 지도가 놓친 잔머리: 머리카락 곁에서 민머리 그림과 다르고, 색이 살보다 머리카락에 가까운 곳
    hw = ero(hair, 2).astype(np.float32); hm = cv2.GaussianBlur(hs * hw[..., None], (0, 0), K * 6) / (cv2.GaussianBlur(hw, (0, 0), K * 6)[..., None] + 1e-3); st = dil(hair, round(K * 8)) & ~hair & ~S['eye'] & (kf > .5) & (df > 22) & (np.linalg.norm(hs - hm, axis=2) < np.linalg.norm(hs - face, axis=2) * 1.3)
    st &= sum(cv2.fillPoly(np.zeros((N, N), np.uint8), [((np.array(p_, float) - HB[:2]) * K).round().astype(np.int32)], 1) for p_ in C['strays']) > 0
    S['bangs'] |= st; hair |= st; vis &= ~st; S['face'] &= ~st; S['body'] &= ~st
ha = np.where(mg > .5, mh, smo(12, 34, df)) * dil(hair, round(K * 1.5)); ha = np.maximum(ha, ero(hair, round(K)) * mh) * np.where(vis & ~dil(hair, 1), smo(20, 44, df), 1); ha = tidy(ha, K * K * 25)
fy, fx = np.where(S['face'] | S['eye']); q = lambda v, a: float(np.quantile(v, a)); chin, brow, fw = q(fy, .998), q(fy, .02), (q(fx, .98) - q(fx, .02)) / 2; fh = chin - brow
# 얼굴: 보이던 곳은 원화, 머리카락에 가렸던 둘레만 채운 그림(원화의 그늘에 맞춰서)
clean = ((cv2.dilate(ha, ell(round(K))) < .05) & (mh > .9) & (kf > .95) & ~dil(df > 22, round(K * .6))).astype(np.float32); base = np.where((kf > .98)[..., None], face, bleed(face, ero(kf > .98, round(K * 2)).astype(np.float32), .5)); rt = np.log((hs + 8) / (base + 8)).clip(-.6, .6); gain = np.exp(cv2.GaussianBlur(rt * clean[..., None], (0, 0), K * 5) / (cv2.GaussianBlur(clean, (0, 0), K * 5)[..., None] + .03)); w_ = (soft(clean, K / 2) * clean)[..., None]; w_ = np.maximum(w_, (soft((vis & (ha < .5)) | S['gear'], .8))[..., None]); filled = base * gain * (1 - w_) + hs * w_
md = np.dstack([cv2.medianBlur(filled[..., i].clip(0, 255).astype(np.uint8), 2 * round(K * 3) + 1) for i in range(3)]).astype(np.float32); dark = ((ha > .5) & (md.mean(2) - filled.mean(2) > 14) & ~dil(S['eye'] | S['gear'], round(K * 3)))[..., None]; filled = filled * (1 - soft(dil(dark[..., 0], 2), 1.2)[..., None]) + md * soft(dil(dark[..., 0], 2), 1.2)[..., None]   # 덜 지워진 잔머리
va = soft(vis, .8) * np.maximum(mh * (mg > .5) * ((ha < .5) | S['gear']), kf); reach = dil(vis, round(K * 9)) & (ha > .3) & (kf > .5); lab_ = cv2.cvtColor((base / 255).clip(0, 1).astype(np.float32), cv2.COLOR_RGB2LAB); tone = np.median(lab_[ero(S['face'], round(K * 2)) & (ha < .05)], 0); flesh = np.hypot(*(cv2.GaussianBlur(lab_[..., 1:], (0, 0), K) - tone[1:]).transpose(2, 0, 1)) < C.get('flesh', 9); reach &= flesh | dil(S['bangs'], 2)   # 옷깃이 얼굴에 딸려 오지 않게 살색만
skin = cv2.morphologyEx((~vis & (ha > .3) & (kf > .5) & flesh & (Y < chin)).astype(np.uint8), cv2.MORPH_OPEN, ell(round(K * 5))) > 0; reach &= dil(skin, 2) | dil(S['bangs'], 2)   # 얇은 조각은 얼굴 윤곽을 다시 그리며 생긴 차이일 뿐이다
fa = np.maximum(va, soft(reach, 1.) * kf); fa = shut(fa, dil(vis, round(K * 3)), 3); fa = shut(fa, (kf > .9) & flesh & (mh > .9), round(K * 3))
# 앞머리 = 이마 쪽 머리 + 숨은 피부를 덮고 있던 머리. 그 밖(얼굴 윤곽 밖)은 얼굴 뒤로 보낸다. 두 층은 같이 움직여 이음매가 보이지 않는다
over = S['bangs'] | ((dil(skin, 2) | dil(reach, 1)) & (ha > .02)); near_ = ~vis | (ha > .3); over = dil(over, round(K)) & near_; fr = ha * soft(over, K / 3); fr = np.where(over, ha, fr); sd = ha * ~ero(over, 2) * ~dil(vis & ~over, round(K * .8))
# ── 몸: 머리 뒤의 목·옷은 머리카락 없는 그림에서
box = np.zeros((H, W), bool); box[HB[1] + 2:HB[1] + HB[2] - 2, HB[0] + 2:HB[0] + HB[2] - 2] = 1; cov = np.maximum(ha, fa) > .02; bodyvis = S['body'] & ~dil(vis, round(K))
gone = dil(vis, round(K * 1.2)) | (cov & (Y < chin - fh * .5) & ~dil(S['body'], round(K * 3))) | (cov & (Y < brow)); ba_h = np.where(cov | ~S['body'], soft(ero(kf > .9, round(K)), 1) * dil(mh > .4, 2), mh) * (1 - soft(gone, 1.)); ba_h *= np.where(cov | dil(S['body'], 3), 1, 0)
show = 1 - smo(.25, .75, np.maximum(ha, fa))[..., None]; body = np.where(box[..., None], paste(hs * show + filled * (1 - show)), src); ba = np.where(box, paste(ba_h), mk); inner = paste(ero(np.maximum(fa, ha) > .9, round(K * 1.5)).astype(np.float32)) > .9
P = {}
if full:
    USE = {n: v for n, v in FULL.items() if n in ('head', 'body') or n in C.get('cloth', {}) or (n[-1] in C.get('arms', {}) and n[:-1] in ('upper', 'fore', 'hand'))}; F = segment('map_full', src, mk, USE, 5); arms = [n for n in USE if n not in ('head', 'body') and F[n].any()]
    for n in [n for n in arms if 'cloth' in n]:   # 옷자락 가장자리에 묻은 몸(부츠·치마) 외곽선은 색이 가까운 쪽으로 돌려준다
        near = F[n] & dil(F['body'], 8); avg = lambda m: cv2.GaussianBlur(src * m[..., None].astype(np.float32), (0, 0), 14) / (cv2.GaussianBlur(m.astype(np.float32), (0, 0), 14)[..., None] + 1e-3)
        a_, b_ = avg(F[n] & ~near), avg(ero(F['body'], 3)); red = lambda v: v[..., 0] - v[..., 1:].mean(2); ink = near & (np.abs(red(src) - red(b_)) < np.abs(red(src) - red(a_))) & (np.abs(red(a_) - red(b_)) > 8); ink &= dil(ero(F['body'] | ink, 1), 2); F[n] &= ~ink; F['body'] |= ink
    for n in [n for n in arms if 'cloth' in n]:   # 지팡이처럼 곧은 무기의 가장자리에 붙은 옷 조각은 옷으로 돌려준다
        for m in [m for m in arms if m.startswith('hand')]:
            nub = F[m] & dil(F[n], 8) & ~(cv2.morphologyEx(F[m].astype(np.uint8), cv2.MORPH_OPEN, ell(5)) > 0); F[m] &= ~nub; F[n] |= nub
    limbs = sum(F[n] for n in arms if 'cloth' not in n) > 0; thin_ = limbs & ~dil(ero(limbs, 15), 17)   # thin_: 폭 30px 이 안 되는 자루
    def behind_pole(m):
        """가는 자루가 옷을 가로지르는 자리: 자루 양쪽 옷의 윤곽을 곧게 이은 모양"""
        o = np.zeros((H, W), np.uint8); k_, l_ = cv2.connectedComponents((thin_ & dil(m, 60)).astype(np.uint8))
        for i in range(1, k_):
            y, x = np.where(m & dil(l_ == i, 7))
            if len(x) > 30: cv2.fillConvexPoly(o, cv2.convexHull(np.stack([x, y], 1).astype(np.int32)), 1)
        return (o > 0) & dil(thin_, 5)
    rear = [n for n in arms if ('cloth' in n or n.startswith('upper')) and n[-1] not in C.get('front', '')]; over_ = dil(sum(F[n] for n in arms if n not in rear) > 0, 2); behind = sum(F[n] for n in rear) > 0
    R = {n: soft(F[n] if n in rear else dil(F[n], 2) & ~(sum(F[m] for m in arms if m != n and 'cloth' not in m) > 0), .9) * mk for n in arms}; R.update({n: R[n] * (1 - soft(dil(limbs, 4), .9)) for n in arms if 'cloth' in n}); every = soft(over_ | behind | (dil(limbs, 4) & dil(sum((F[n] for n in arms if 'cloth' in n), np.zeros((H, W), bool)) > 0, 1)), .9); b2 = fit('body', src).clip(0, 255); k2 = soft(ero(key(b2) > .95, 2), .8); b2 = wash(b2, 1 - key(b2), 7); ba = ba * (1 - every); seen = ((ba > .98) & (k2 > .98)).astype(np.float32); rt = np.log((src + 6) / (b2 + 6)).clip(-.25, .25); gain = np.exp(cv2.GaussianBlur(rt * seen[..., None], (0, 0), 14) / (cv2.GaussianBlur(seen, (0, 0), 14)[..., None] + .02))
    z = dil(over_, 1) & (k2 > .02) & ~dil(mk < .3, 1) & dil(ba > .9, C.get('behind', 60)); body[z] = (b2 * gain)[z]; lid_ = smo(.2, .7, sum(R[n] for n in arms if n not in rear))[..., None]; body = body * lid_ + np.where((paste(cov.astype(np.float32)) > .01)[..., None], body, src) * (1 - lid_); ba = np.where(z, np.maximum(ba, k2 * np.minimum(1, every * 2)), ba); body = bleed(body, ba, .8); ba = shut(ba, dil(over_, 4) & (mk > .5), 4)   # 몸과 팔이 갈린 자리의 실금
neckcov = inner & (paste(ero((mh > .5) & (kf > .5), round(K * 6)).astype(np.float32)) > .5) & dil(paste(vis.astype(np.float32)) > .5, 2); body, ba = lay(body, ba, neckcov.astype(np.float32), 13); gem = (paste(((kf > .9) & (np.maximum(ha, mh * vis) > .5) & (Y > chin - fh * .5)).astype(np.float32)) > .5) * np.clip(shut(ba, True, 10) - ba, 0, 1)   # 귀걸이처럼 목 앞에 걸린 것이 남긴 구멍
if gem.any(): body = bleed(body, ba * (gem < .05)); ba = np.maximum(ba, gem)
ba = shut(ba, dil(neckcov, 6), 9); ba = tidy(shut(ba, dil(neckcov, 4) & (paste(ero((mh > .5) & (kf > .5), round(K * 2)).astype(np.float32)) > .5), 11), 400); body = bleed(body, ba)

if C.get('under'):   # 어깨에 걸친 머리 밑: 머리가 비켜도 그린 살빛 대신 원화의 머리색이 보인다
    u_ = soft(sum(cv2.fillPoly(np.zeros((H, W), np.uint8), [np.array(p_, np.int32)], 1) for p_ in C['under']) > 0, 1.5) * mk; body = body * (1 - u_[..., None]) + src * u_[..., None]; ba = np.maximum(ba, u_)

# ── 축
ox = lambda v: round(HB[0] + v / K, 1); oy = lambda v: round(HB[1] + v / K, 1); ny, nx = np.where(dil(vis, round(K * 2)) & dil(S['body'], round(K * 2)) & (Y > chin - fh * .5) & (abs(X - np.median(fx)) < fw)); nx = np.median(nx) if len(nx) else np.median(fx); foot = q(np.where(mk > .5)[0], .999); cO = oy(chin); chestY = cO + .13 * (foot - cO); row = np.where((ba > .5)[int(chestY)])[0]
hy = np.where(ha > .5)[0]; J = dict(neck=[ox(nx), oy(chin - fh * .02)], face=[ox(np.median(fx)), oy(np.median(fy))], faceHalf=round(fw / K, 1), hip=round(cO + .335 * (foot - cO)), chest=[float(np.median(row)) if len(row) else ox(nx), round(chestY)], hairTop=oy(brow + fh * .25), hairTip=oy(q(hy, .995)), swordTip=[0, 0], shoulderL=[0, 0], elbowL=[1, 0], wristL=[2, 0], shoulderR=[0, 0], elbowR=[1, 0], wristR=[2, 0])
def meet(a, b):
    y, x = np.where(dil(F[a], 4) & dil(F[b], 4)); return None if len(x) < 5 else np.array([x.mean(), y.mean()])
if full:
    J['free'] = []; flesh = dil(sum(F[n] for n in F if n == 'body' or n.startswith(('upper', 'fore'))) > 0, 3); isin = lambda p: bool(flesh[int(np.clip(p[1], 0, H - 1)), int(np.clip(p[0], 0, W - 1))])   # 머리카락을 뺀 몸
    for s in 'LR':
        u, f, h = 'upper' + s, 'fore' + s, 'hand' + s
        if f not in arms: continue
        e, w = meet(u, f) if u in arms else None, meet(f, h) if h in arms else None
        if e is None or w is None: note.append(f'{s} 팔: 관절을 찾지 못함 → char.json joints 에 적을 것'); continue
        y, x = np.where(F[u]); d = np.array([x.mean(), y.mean()]) - e; d = d / (np.linalg.norm(d) + 1e-6) + [0, -1]; sh = e + d / (np.linalg.norm(d) + 1e-6) * np.linalg.norm(w - e) * 1.1; tall = foot - cO; v = sh - e
        if v[1] < -.5 * np.linalg.norm(v) and sh[1] > cO + .1 * tall: sh = e + v * ((e[1] - cO - .085 * tall) / -v[1]) if e[1] > cO + .1 * tall else sh   # 옷에 가린 어깨: 팔 방향을 따라 몸 비율의 어깨 높이(턱 밑 .085)까지 올린다
        if mk[int(np.clip(sh[1], 0, H - 1)), int(np.clip(sh[0], 0, W - 1))] < .5: far_ = np.hypot(x - e[0], y - e[1]); t = far_ > np.quantile(far_, .8); sh = np.array([x[t].mean(), y[t].mean()])   # 팔과 몸 사이 빈 곳에 떨어졌으면 보이는 위팔의 끝에서 잡는다
        if not isin(sh):   # 등 뒤 긴 머리 위에 떨어졌으면 팔꿈치 쪽으로 내려와 몸에 닿는 곳에서 조금 더 안으로
            t = next((t for t in np.arange(0, .6, .02) if isin(sh + (e - sh) * t)), None); sh = sh if t is None else sh + (e - sh) * min(t + .1, .6)
        up_, fo_ = np.linalg.norm(sh - e) / tall, np.linalg.norm(w - e) / tall; at = mk[int(np.clip(sh[1], 0, H - 1)), int(np.clip(sh[0], 0, W - 1))]
        odd = [t for t, c in (('어깨가 몸 밖', at < .5 or not isin(sh)), ('어깨 높이가 목·가슴 사이를 벗어남', not cO - .02 * tall < sh[1] < cO + .16 * tall), (f'아래팔 길이 {fo_:.2f}(보통 .08~.19)', not .08 <= fo_ <= .19), (f'위팔 길이 {up_:.2f}(보통 .09~.23)', not .09 <= up_ <= .23)) if c]
        note.append(f"관절 {s}: {'손으로 적은 축을 씀' if 'elbow' + s in C.get('joints', {}) else '괜찮음' if not odd else ', '.join(odd) + ' → check_map.jpg 를 보고 joints 에 적을 것'} (위팔 {up_:.2f}, 아래팔 {fo_:.2f})"); J.update({'shoulder' + s: sh.round(1).tolist(), 'elbow' + s: e.round(1).tolist(), 'wrist' + s: w.round(1).tolist()}); J['free'].append(s)
    if any('plant' in a for a in C['arms'].values()): J['plant'] = {s: a['plant'] for s, a in C['arms'].items() if 'plant' in a}   # 바닥에 짚은 무기: 끝을 축으로 돈다
    if 'grip' in C and 'handR' in arms: J['grip'] = C['grip']; F['handL'] = F['handL'] | F['handR']; R['handL'] = np.maximum(R['handL'], R['handR']); arms.remove('handR')   # 두 손으로 쥔 무기: 두 손과 무기가 한 덩어리
    for n in C.get('cloth', {}):   # 옷자락: 몸에 붙은 위쪽이 뿌리, 거기서 가장 먼 곳이 끝
        y, x = np.where(F[n] & dil(F['body'] | sum(F[m] for m in arms if m != n and 'cloth' not in m) > 0, 6)); p = np.array([x, y], float); 
        if p.shape[1] < 9: note.append(n + ': 몸에 붙은 곳을 찾지 못함'); continue
        root = p[:, p[1] <= np.quantile(p[1], .15)].mean(1); y, x = np.where(F[n]); d = np.hypot(x - root[0], y - root[1]); far = d >= np.quantile(d, .96); J.setdefault('flows', {})[n] = dict(on='body', follow=True, root=root.round(1).tolist(), tip=[round(float(x[far].mean()), 1), round(float(y[far].mean()), 1)], amp=round(float(d.max()) * .035, 1), speed=1.5)
# 눈꺼풀: 뜬 눈과 감은 눈의 차이에서 속눈썹 선을 찾는다
near = dil(S['eye'], round(K * 5)) if S['eye'].any() else dil(vis, 1); blob = cv2.morphologyEx(((abs(closed - hs).max(2) > 28) & near).astype(np.uint8), cv2.MORPH_CLOSE, ell(round(K * 1.5))); n_, l_, t_, _ = cv2.connectedComponentsWithStats(blob); lash_ = (hs.mean(2) - closed.mean(2) > 25) & dil(S['eye'], round(K * 11)) & ~hair   # lash_: 눈 밖으로 뻗은 감은 속눈썹 끝
eyes = sorted([i for i in range(1, n_) if t_[i, 4] > K * K * 6], key=lambda i: t_[i, 0]); lid = np.zeros((N, N), bool); cur = dict(top=[], open=[], closed=[])
lo, lc = (cv2.GaussianBlur(i.mean(2), (0, 0), K / 4) for i in (hs, closed))
for i in eyes:
    m = l_ == i; lid |= dil(cv2.drawContours(np.zeros((N, N), np.uint8), cv2.findContours(m.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0], -1, 1, -1) > 0, 2); k_, g_ = cv2.connectedComponents((lash_ | m).astype(np.uint8)); lid |= dil(lash_ & np.isin(g_, np.unique(g_[m])), 1); x0, x1 = t_[i, 0], t_[i, 0] + t_[i, 2] - 1; xs = np.linspace(x0 + (x1 - x0) * .06, x1 - (x1 - x0) * .06, 24).round().astype(int); A = {'open': [], 'closed': []}; tp = []; skin_ = []
    for x in xs:
        y = np.where(m[:, x])[0]; a, b = y.min(), y.max(); tp.append(a); c = lo[a:b + 1, x]; A['open'].append(a + int(np.argmax(c <= c.min() + (c.max() - c.min()) * .3))); A['closed'].append(a + int(np.argmin(lc[a:b + 1, x]))); skin_.append(not hair[A['closed'][-1], x])
    fitc = lambda v: np.polyval(np.polyfit(xs, v, 2), xs); o = fitc(A['open']); cy, ok = np.array(A['closed'], float), np.array(skin_)
    if ok.sum() < 8: ok[:] = True
    for _ in range(4):   # 눈꼬리 옆의 어두운 머리카락을 속눈썹으로 읽은 점은 빼고 곡선을 맞춘다
        c = np.polyval(np.polyfit(xs[ok], cy[ok], 2), xs); r_ = abs(cy - c); keep = ok & (r_ < max(K * 1.5, 2.5 * np.median(r_[ok])))
        if keep.sum() < 8 or (keep == ok).all(): break
        ok = keep
    c = np.maximum(c, o + 1); t = np.minimum(fitc(tp), o - K * 1.2)
    for j in range(0, 24, 4): [cur[n].append((ox(xs[j]), oy(v[j]))) for n, v in (('top', t), ('open', o), ('closed', c))]
if not eyes: note.append('감은 눈의 차이를 찾지 못함: closed.png 를 볼 것')
J['lid'] = cur; J.setdefault('flows', {}).update({n: dict(on='head', follow=True, **{k: v[k] for k in v if k != 'area'}) for n, v in C.get('trim', {}).items()}); [J['flows'].setdefault(n, {}).update(v) for n, v in C.get('flows', {}).items()]; J.update({k: C.get(k, v) for k, v in dict(swagger=.6, tempo=.62, sway=1, hairGain=1.8, armGain=1.7, breathe=2.2).items()}); J.update(C.get('joints', {})); rig = dict(size=[W, H], joints=J, parts=[]); save = saver(OUT, rig, (W, H))

# ── 저장: 뒤 → 앞
hz = round(HB[2] * 2); rs = lambda a: cv2.resize(a.astype(np.float32), (hz, hz), interpolation=cv2.INTER_AREA); hr = (*HB[:2], HB[2], HB[2]); put = lambda n, c, a: save(n, rs(c), rs(a), hr)
hid = [n for n in ('upperL', 'upperR') if n[-1] not in C.get('front', '')]; fc = [n for n in ('clothA', 'clothB') if n[-1] in C.get('front', '')]; order = C.get('order', [*[n for n in ('clothA', 'clothB') if n not in fc], *(['back', 'rear', *hid] if C.get('hairBehind') else [*hid, 'back']), 'body', *fc, *[n for n in ('upperL', 'upperR') if n not in hid], 'foreL', 'foreR', 'handL', 'handR', 'side', 'head', 'lid', 'hair']); still = np.clip(ba, 0, 1)
trim = {n: fa * poly_in(v['area'], N, N) for n, v in C.get('trim', {}).items()}; order = [m for n in order for m in ([*trim, n] if n == 'head' and not set(trim) & set(order) else [n])]   # 머리에 묶인 리본·술: 머리 파츠에서 떼어 따로 날린다
limbN = cv2.resize(dil(limbs, 4)[HB[1]:HB[1] + HB[2], HB[0]:HB[0] + HB[2]].astype(np.float32), (N, N)) > .3 if full else np.zeros((N, N), bool)
pure = ((ha > .9) & ~dil(limbN | S['body'] | S['gear'], round(K * 4))).astype(np.float32); locks = cv2.GaussianBlur(bleed(hs, pure if pure.any() else ha, .5), (0, 0), K * 2); lum = hs.mean(2); inky = soft(dil((lum < np.median(lum[pure > 0]) * .62 if pure.any() else lum < 0) & dil(limbN | S['body'], round(K * 5)), 1), .8)[..., None]; strands = hs * (1 - inky) + locks * inky   # 머리카락에 묻은 옷 외곽선은 머리색으로
thin = ~sum([poly_in(p_, N, N) for p_ in C['frontHair']], np.zeros((N, N), bool)) if 'frontHair' in C else (sd > .3) & ~dil(ero(sd > .5, round(K * 3.5)), round(K * 5)); rearhair = sd * ((kf < .5) | thin) if C.get('hairBehind') else sd * 0; sd = np.where((dil(rearhair > .02, 1) & (kf < .5)) | thin, 0, sd) if C.get('hairBehind') else sd   # 몸 윤곽 밖의 긴 머리는 몸과 팔 뒤로
for n in order:
    if n == 'body': save('body', body, ba)
    elif n == 'back' and C.get('back', True) and (ha > .5).any():   # 머리카락 받침: 고개가 돌아 머리와 옷·얼굴 사이가 벌어져도 배경 대신 그늘진 머리카락이 보인다
        q = max(1, round(K * 22 / 4)); sm = lambda v: cv2.resize(v.astype(np.float32), (N // 4, N // 4), interpolation=cv2.INTER_AREA); ho, bo = sm(ha), sm(locks); ext = (cv2.dilate(ho, ell(q)) > .5) & (cv2.erode(sm(mh), ell(max(1, round(K * 11 / 4)))) > .6) & ~(sm(limbN) > .3); big = lambda v: cv2.resize(v.astype(np.float32), (N, N), interpolation=cv2.INTER_CUBIC)
        put('back', big(cv2.GaussianBlur(bo, (0, 0), K * .8)) * C.get('shade', .62), big(soft(ext, 1.2)).clip(0, 1))
    elif n == 'rear' and (rearhair > .5).any():   # 팔·몸 둘레 몇 픽셀은 살색이 묻었으니 빼고 머리색으로 메운다
        rc, ra = lay(strands, rearhair * ~limbN, np.maximum(kf, limbN * (mh > .5)), round(K * 14), locks); _, lab, st, _ = cv2.connectedComponentsWithStats((ra > .1).astype(np.uint8)); put('rear', rc, ra * (1 - np.isin(lab, [i for i in range(1, len(st)) if st[i, 4] < (K * 24) ** 2 and dil(limbN | S['body'], round(K * 14))[lab == i].mean() > .5])))   # 옷 둘레에 떨어져 떠다니는 작은 조각만 버린다(머리 옆 가닥은 진짜 머리카락)
    elif n == 'side' and (sd > .5).any(): put('side', *lay(hs if 'frontHair' in C else strands, sd, np.maximum(fr, dil(fa > .1, round(K * 1.2))), round(K * 6), locks))
    elif n in trim: put(n, bleed(hs, trim[n], .9), trim[n])
    elif n == 'head': rest = fa * np.prod([1 - np.clip(t / np.maximum(fa, 1e-3), 0, 1) for t in trim.values()] or [np.ones((N, N))], 0); put('head', bleed(filled, rest, .95), rest)
    elif n == 'lid' and eyes: put('lid', closed, soft(lid, K / 3))
    elif n == 'hair' and (fr > .5).any(): put('hair', bleed(hs, fr, .9), fr)
    elif full and n in arms and 'cloth' in n:   # 옷자락은 팔 밑으로 이어 주되, 옷과 몸 사이에 낀 자리만(바깥으로 삐져나오지 않게)
        below = np.cumsum((R[n] > .5)[::-1], 0)[::-1] > 0; side_ = lambda v: np.maximum.accumulate(v, 1); both = side_(R[n] > .5) & side_((R[n] > .5)[:, ::-1])[:, ::-1]; tuckin = below | both; solid = sum(R[m] for m in arms if 'cloth' in m) + ba > .5; mid = cv2.morphologyEx(np.pad(solid.astype(np.uint8), 60), cv2.MORPH_CLOSE, ell(42))[60:-60, 60:-60] > 0; mid |= C.get('tuck', False) & ero(mk > .5, 6); in_ = ero(R[n] > .9, 3); plain_ = cv2.GaussianBlur(cv2.medianBlur(bleed(src, (in_ if in_.any() else R[n] > .5).astype(np.float32), .5).clip(0, 255).astype(np.uint8), 41).astype(np.float32), (0, 0), 2)   # 가려진 자리는 둘레에서 가장 넓은 색으로: 금색 무늬가 번져 얼룩지지 않는다
        col_, al_ = lay(src, R[n], np.maximum(behind_pole(R[n] > .5) * 1., np.maximum(tuckin * np.maximum(still * (n not in fc), dil(limbs, 5) & mid), np.maximum(0, sum([R[m] for m in order[order.index(n) + 1:] if m in arms and 'cloth' in m], np.zeros((H, W)))))), 34, plain_)
        own = soft(F[n] & ~dil(limbs, 2) & ero(mk > .9, 1), .8)[..., None]; save(n, col_ * (1 - own) + src * own, al_)   # 팔·무기 바로 옆이라도 덮이지 않는 곳은 원화 픽셀 그대로
    elif full and n in arms: late = [m for m in order[order.index(n) + 1:] if m in arms and (m[-1] == n[-1] or 'cloth' in n)]; n in F and save(n, *lay(src, R[n], sum([R[m] for m in late], still * (order.index(n) < order.index('body'))), 34 if 'cloth' in n else 16))
fill(OUT, rig, C, mk, note)   # 가려져 있던 뒷머리와 뒷자락
json.dump(rig, open(OUT + '/rig.json', 'w'), indent=1); Image.open(C.get('bg', 'bg.png')).convert('RGB').resize((W, H)).save(OUT + '/bg.webp', quality=88)
# ── 가만히 있을 때 원화와 같은가
T = Image.open(OUT + '/bg.webp').convert('RGBA')
for q_ in rig['parts']:
    if q_['name'] != 'lid': x, y, w, h = q_['rect']; t = Image.new('RGBA', (W, H)); t.paste(Image.open(f"{OUT}/{q_['name']}.webp").resize((round(w), round(h)), Image.LANCZOS), (round(x), round(y))); T = Image.alpha_composite(T, t)
T = np.asarray(T.convert('RGB')).astype(np.float32); df_ = cv2.GaussianBlur(abs(T - src).max(2) * ero(mk > .9, 2), (0, 0), 2); n_, l_, t_, c_ = cv2.connectedComponentsWithStats((df_ > 34).astype(np.uint8)); bad = sorted((i for i in range(1, n_) if t_[i, 4] > 40), key=lambda i: -t_[i, 4])[:5]
note.append(f'원화와 다른 자리(x, y, 넓이): {[(int(c_[i][0]), int(c_[i][1]), int(t_[i, 4])) for i in bad]}, 평균 차이 {df_[mk > .9].mean():.1f}'); tile = [np.hstack([cv2.resize(v[max(0, int(c_[i][1]) - 60):][:120, max(0, int(c_[i][0]) - 60):][:, :120].copy(), (360, 360)) for v in (src, T)]) for i in bad]
if tile: Image.fromarray(np.vstack(tile).clip(0, 255).astype(np.uint8)).save('check_rest.jpg', quality=90)
elif os.path.exists('check_rest.jpg'): os.remove('check_rest.jpg')
# ── 검수판
tint = lambda im, T, tab: np.where(sum(T.values())[..., None] > 0, im * .45 + .55 * sum(T[n][..., None] * np.array([int(tab[n][i:i + 2], 16) for i in (0, 2, 4)]) for n in T), im * .3); V = [cv2.resize(tint(hs, S, HEAD).astype(np.float32), (1200, 1200))]
if full:
    v = tint(src, F, USE).astype(np.uint8).copy(); pt = lambda p: tuple(int(a) for a in p); [cv2.line(v, pt(J[a + s]), pt(J[b + s]), (255, 255, 255), 2) for s in J['free'] for a, b in (('shoulder', 'elbow'), ('elbow', 'wrist'))]; cv2.line(v, pt(J['neck']), pt((J['chest'][0], J['hip'])), (255, 255, 255), 2)
    [cv2.circle(v, pt(p), 9, (255, 255, 255), 3) for p in [J['neck'], J['chest'], (J['chest'][0], J['hip'])] + [J[n + s] for s in J['free'] for n in ('shoulder', 'elbow', 'wrist')]]; V.append(cv2.resize(v, (800, 1200)).astype(np.float32))
Image.fromarray(np.hstack(V).clip(0, 255).astype(np.uint8)).save('check_map.jpg', quality=90); board(OUT, rig, dict(upperL=(-60, -40), foreL=(-90, 40), handL=(-110, 110), upperR=(60, -40), foreR=(90, 40), handR=(110, 110), head=(200, -40), hair=(330, 60), side=(-200, 0), lid=(200, 160)), 'check_parts.jpg'); print('\n'.join(note)); print('축', json.dumps({k: v for k, v in J.items() if k not in ('lid', 'flows')}, ensure_ascii=False))
if C.get('hairBehind') and 'frontHair' not in C: print('참고: 옷 앞으로 내려온 머리 가닥이 check_rest.jpg 에서 끊겨 보이면 char.json 의 frontHair 에 그 가닥의 다각형을 적으세요.')
