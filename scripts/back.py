"""가려진 뒷머리와 뒷자락 메우기. cut.py 가 파츠를 저장한 뒤 부른다.
원화에서 보이던 픽셀은 그대로 두고, 다른 파츠에 덮여 있던 자리만 hairback.png · clothback.png 로 채운다. 그 뒤에 온전한 뒷머리(back)와 뒷자락(clothBack)을 한 겹 더 깐다. 그림이 없으면 아무것도 하지 않는다"""
import os
from rigkit import np, cv2, Image
el = lambda n: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * n + 1,) * 2); dil = lambda m, n: cv2.dilate(m.astype(np.float32), el(n)); ero = lambda m, n: cv2.erode(m.astype(np.float32), el(n)); blur = lambda m, s: cv2.GaussianBlur(m.astype(np.float32), (0, 0), s)
rgb = lambda f: np.asarray(Image.open(f).convert('RGB')).astype(np.float32)
def cloths(C): return [n for n in C.get('cloth', {}) if n[-1] not in C.get('front', '')]   # 몸 앞에 놓인 옷자락은 뒤를 메울 것이 없다

def fill(OUT, rig, C, mask, note):
    src = rgb('src.png'); (W, H), J, green = rig['size'], rig['joints'], C.get('screen') == 'green'; P = {p['name']: p for p in rig['parts']}; order = [p['name'] for p in rig['parts'] if p['name'] != 'lid']
    spill = (lambda a: a[..., 1] - np.maximum(a[..., 0], a[..., 2])) if green else (lambda a: np.minimum(a[..., 0], a[..., 2]) - a[..., 1])   # 바탕색이 묻은 정도
    # 원화에서 배경이 보이는 곳: 가만히 있을 때 새 그림이 비치면 안 된다. 은장식이나 흰 장갑 속의 비슷한 회색은 배경이 아니다
    if C.get('flat'):
        m = cv2.morphologyEx((abs(src - np.array(C['flat'], np.float32)).max(2) < 9).astype(np.uint8), cv2.MORPH_OPEN, el(1)); _, l, t, _ = cv2.connectedComponentsWithStats(m); g = src.mean(2); sd = cv2.blur(g ** 2, (5, 5)) - cv2.blur(g, (5, 5)) ** 2
        seen = np.isin(l, [i for i in range(1, len(t)) if t[i, 4] > 5000 or t[i, 4] > 60 and np.median(sd[l == i]) < 1.5]).astype(np.float32)
    else: seen = (mask < .3).astype(np.float32)
    def spread(n, S):   # 파츠를 원화의 S배 화면에 편다
        im = np.asarray(Image.open(f'{OUT}/{n}.webp').convert('RGBA')).astype(np.float32); x, y, w, h = P[n]['rect']; al = im[..., 3:] / 255
        o = cv2.warpAffine(np.dstack([im[..., :3] * al, al]), np.array([[w * S / im.shape[1], 0, x * S], [0, h * S / im.shape[0], y * S]], np.float32), (W * S, H * S)); return o[..., :3] / np.maximum(o[..., 3:], 1e-3), o[..., 3]
    def save(n, c, a, S, at=None):
        ys, xs = np.where(a > .01); x0, x1, y0, y1 = max(xs.min() - 4, 0), min(xs.max() + 5, W * S), max(ys.min() - 4, 0), min(ys.max() + 5, H * S); rect = [round(float(v) / S, 2) for v in (x0, y0, x1 - x0, y1 - y0)]
        Image.fromarray(np.dstack([c.clip(0, 255), a.clip(0, 1) * 255])[y0:y1, x0:x1].round().astype(np.uint8)).save(f'{OUT}/{n}.webp', quality=92, alpha_quality=95, exact=True, method=5)
        if n in P: P[n]['rect'] = rect
        else: P[n] = dict(name=n, rect=rect); rig['parts'].insert(at, P[n])
    def tidy(a, vis):   # 새로 그린 곳에서 떨어져 나온 작은 조각은 떠다녀 보이니 버린다. 원화에서 보이던 조각은 둔다
        _, l, t, _ = cv2.connectedComponentsWithStats((a > .1).astype(np.uint8)); big = t[1:, 4].max() if len(t) > 1 else 0; own = np.bincount(l.ravel(), (vis > .5).ravel(), len(t))
        return a * (1 - dil(np.isin(l, [i for i in range(1, len(t)) if t[i, 4] < big * .03 and own[i] < t[i, 4] * .4]), 2))
    def layer(names, f, S):
        alpha = {n: spread(n, S)[1] for n in order}; part, vis = {}, {}
        for n in names: part[n] = spread(n, S); vis[n] = part[n][1] * np.prod([1 - alpha[m] for m in order[order.index(n) + 1:]] or [np.ones((H * S, W * S))], 0)   # vis: 다른 파츠에 덮이지 않고 보이는 곳
        v = sum(vis.values()); c = sum(part[n][0] * vis[n][..., None] for n in names) / np.maximum(v, 1e-3)[..., None]
        D = cv2.resize(rgb(f + '.png'), (W * S, H * S), interpolation=cv2.INTER_CUBIC).clip(0, 255); e = spill(D); own = spill(c)[v > .95]; lo = max(6, float(np.percentile(own, 97)) + 4 if own.size else 6); a = np.clip(1 - (e - lo) / 60, 0, 1)
        inner = ero(a > .98, 3 * S - 2); w = blur(inner, 3 * S); near = blur(D * inner[..., None], 3 * S) / np.maximum(w, 1e-3)[..., None]; D = np.where(((inner < .5) & (w > .02))[..., None], near, D)   # 테두리는 바탕색이 섞였으니 안쪽 색으로
        m = (v > .95) & (a > .95)
        if m.sum() < 500: note.append(f'{f}: 원화와 겹치는 곳이 거의 없어 쓰지 않음 → 그 그림만 지우고 다시 그릴 것'); return None
        q = np.linspace(3, 97, 20)
        for i in range(3):   # 다시 그린 색을 원화에서 보이던 같은 자리의 색에 맞춘다
            s, t = np.percentile(D[..., i][m], q) + np.arange(20) * 1e-3, np.percentile(c[..., i][m], q); D[..., i] = np.interp(D[..., i], np.r_[-1, s, 256], np.r_[max(0, t[0] - s[0]), t, min(255, t[-1] + 255 - s[-1])])
        tint = lambda T: T[..., 1] - (T[..., 0] + T[..., 2]) / 2
        if f == 'hairback': k = (D[..., 0] + D[..., 2]) / 2; D[..., 1] = np.minimum(D[..., 1], k + np.percentile(tint(c)[m], 75)) if green else np.maximum(D[..., 1], k + np.percentile(tint(c)[m], 25))   # 머리에 원화에 없던 바탕색 기를 남기지 않는다
        whole = float((a > .5)[v > .5].mean()); note.append(f'{f}: 원화의 보이는 곳과 겹침 {whole:.2f}' + ('' if whole > .7 else ' → 모양이 밀렸다. 그 그림만 지우고 다시 그릴 것'))
        bare = cv2.resize(seen, (W * S, H * S), interpolation=cv2.INTER_LINEAR) > .5; return D, a, alpha, part, vis, bare, 1 - np.clip(blur(dil(bare, S), .7 * S), 0, 1)
    # ── 옷자락: 가려졌던 자리의 번진 채움을 그림으로 바꾸고, 맨 뒤에 온전한 뒷자락을 깐다
    names = [n for n in cloths(C) if n in P and n in J.get('flows', {})]
    if names and os.path.exists('clothback.png') and (r := layer(names, 'clothback', 1)):
        D, a, alpha, part, vis, bare, clear = r
        for n in names: c, o = part[n]; v = np.clip(blur((vis[n] > .6) | (o < .5) & (vis[n] > o * .6), .7), 0, 1); k = ((1 - v) * (a > .5))[..., None]; save(n, c * (1 - k) + D * k, o * v + np.minimum(o, a) * (1 - v), 1)
        F = [J['flows'][n] for n in names]; mid = lambda t: [round(float(np.mean([f[t][i] for f in F])), 1) for i in (0, 1)]
        J['flows']['clothBack'] = {**dict(on='body', follow=True, root=mid('root'), tip=mid('tip'), amp=round(float(np.mean([f['amp'] for f in F])) * .6, 1), speed=F[0]['speed']), **C.get('flows', {}).get('clothBack', {})}
        save('clothBack', D * .93, np.minimum(a, blur(ero(~bare, 3), 1)) * clear, 1, 0)
    # ── 머리: 긴 머리(rear)는 몸·팔·얼굴 밑까지 한 덩어리로 잇고, 고개가 돌 때 벌어지는 틈은 뒷머리(back)가 받친다
    S = 2 if W * H < 4e6 else 1; long_ = 'rear' in P; names = ['rear'] if long_ else [n for n in ('side', 'hair') if n in P]
    if names and C.get('back', True) and os.path.exists('hairback.png') and (r := layer(names, 'hairback', S)):
        D, a, alpha, part, vis, bare, clear = r
        if long_:
            c, o = part['rear']; v = np.clip(blur(vis['rear'] > .6, S / 2), 0, 1); over = np.max([alpha[n] for n in order[order.index('rear') + 1:]], 0); pad = 30 * S; over = np.maximum(over, cv2.morphologyEx(np.pad(over, pad), cv2.MORPH_CLOSE, el(12 * S))[pad:-pad, pad:-pad] * ~bare); cover = np.clip(blur(ero(over > .9, 1), S / 2), 0, 1)
            w = np.clip((1 - v) * cover + (o < .05), 0, 1)[..., None]; save('rear', c * (1 - w) + D * w, tidy(np.maximum(o * (1 - cover), np.minimum(a, np.maximum(cover, o)) * clear), vis['rear']), S)
        save('back', D * (C.get('shade', .62) + (.18 if long_ else .1)), tidy(np.minimum(a, blur(ero(~bare, 11 * S), S)) * clear, a * 0), S, [p['name'] for p in rig['parts']].index('rear' if long_ else 'body' if 'body' in P else rig['parts'][0]['name']))
