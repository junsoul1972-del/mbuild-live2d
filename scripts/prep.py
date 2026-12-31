"""1단계: 머리 확대본·윤곽 마스크·주문서를 만들고 Codex 로 재료 그림을 한 장씩 그린다.
python prep.py <인물 폴더> [--jobs N] [--pad 왼,위,오,아래] [--prompts] [--no-draw]   (N장씩 나란히, 최대 4)      폴더에 src.png(전신 원화)와 char.json 이 있어야 한다. 이미 있는 그림은 건너뛴다."""
import json, os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rigkit import np, Image, need, draw_all
from back import cloths

HEAD = dict(bangs='FF0000', side='FF00FF', face='00FF00', eye='FFFFFF', gear='00FFFF', body='0000FF')
FULL = dict(head='FF0000', body='0000FF', upperL='00FF00', foreL='00FFFF', handL='808080', upperR='FFFF00', foreR='FF00FF', handR='FF8000', clothA='FFFFFF', clothB='8000FF')
BASE = ("Use the image generation tool in EDIT mode on the attached image. This is a registered layer for a Live2D style rig, so everything that remains must stay at its EXACT original pixel position, "
        "scale, colours, line work and painted illustration style. Do not re-center, crop, zoom or restyle. Same aspect ratio as the input.\n")
MAP = ("Use the image generation tool in EDIT mode on the attached image. Turn it into a flat colour-coded SEGMENTATION MAP of the character, registered exactly on the attached image: every silhouette and every border between parts stays at its EXACT original pixel position, "
       "same scale, same framing, same aspect ratio. Each region is one perfectly flat colour with hard edges: no outlines, no shading, no texture, no gradients, no text.\n")

HIDE = (" Paint the hidden parts at the same finished quality as the visible parts: same strands or folds, same pattern, same line work, a little darker where they lie in shadow. No holes, no blur, no smears, no silhouette or outline of the removed body. "
        "Replace the whole background with one perfectly flat pure magenta colour #FF00FF, no shadow, no gradient.")

def prompts(c):
    who, hair, eyes = c.get('who', 'character'), c.get('hair', 'hair'), c.get('eyes', 'both eyes')
    P = dict(
        closed=('head', BASE + f"Change ONLY the eyes of this {who}: {eyes} gently and fully closed, upper lash line resting in a soft downward curve at the position of the lower lid, clean eyelid skin above. Eyebrows stay in place. Everything else stays pixel identical."),
        face=('head', BASE + f"Remove ALL hair ({hair}) from this {who} so that only the bare head remains as a face base. Keep the face outline, eyes, eyebrows, nose, mouth, ears and everything worn on the head or face that is not hair exactly identical and in place. "
              "Paint what the hair was hiding: smooth forehead, temples, cheeks and jaw line, ears, a round bald scalp, the full neck, the collar, shoulders and clothes. No hair shadows. Replace the background with one perfectly flat pure magenta colour #FF00FF."),
        map_head=('head', MAP + f"Colours: #{HEAD['bangs']} = hair lying IN FRONT of the face or forehead and the hair on top of the skull; #{HEAD['side']} = all other hair: locks hanging beside or behind the cheeks, jaw, neck and shoulders; #{HEAD['face']} = face skin and ears down to the jaw line; "
                  f"#{HEAD['eye']} = the visible eyes including lashes; #{HEAD['gear']} = things worn on the head or face (hats, bands, patches, earrings); #{HEAD['body']} = neck, clothes, everything else of the character; #000000 = background."))
    if c.get('back', True):   # 얼굴·몸·팔에 가려 있던 뒷머리
        P['hairback'] = ('src', BASE + f"Keep ONLY the hair of this {who}: {hair}. Remove everything else completely: face, ears, neck, clothes, torso, both arms, hands, held objects, legs, shoes, everything worn in the hair. Also remove the bangs and front locks, so that we look at the BACK hair. "
                         "Where the face, neck, shoulders, arms and body were covering it, paint the complete back hair as one continuous unbroken mass: " + c.get('hairBack', "from the crown, behind the face and neck, down to its real length, joining the visible locks on the left and on the right into one head of hair")
                         + ". The outer silhouette of the hair stays exactly as in the picture." + HIDE)
    if c.get('level') == 'full':
        A, T, side = c.get('arms', {}), c.get('cloth', {}), dict(L='LEFT', R='RIGHT')
        gone = [f"the complete arm on the {side[k]} side of the picture from the shoulder to the fingers with everything it holds ({a['look']})" for k, a in A.items()] + [f"this loose cloth: {t}" for t in T.values()]
        P['body'] = ('src', BASE + f"Remove from this {who}: the entire head with all hair; " + '; '.join(gone) + ". Keep neck, torso, remaining clothes, legs and shoes exactly as they are. "
                     "Cleanly paint what the removed things were hiding, shoulders ending in smooth rounded caps under the clothes. Replace the whole background with one perfectly flat pure magenta colour #FF00FF, no shadow, no gradient.")
        col = [f"#{FULL['head']} = head and all hair"] + [f"#{FULL[n + k]} = {t} on the {side[k]} side of the picture ({a[f]})" for k, a in A.items() for n, t, f in (('upper', 'upper arm', 'upper'), ('fore', 'forearm', 'fore'), ('hand', 'hand with everything it holds', 'hand'))]
        col += [f"#{FULL[n]} = loose cloth: {t}" for n, t in T.items()] + [f"#{FULL['body']} = the rest of the character: neck, torso, other clothes, legs, shoes", "#000000 = background"]
        if cloths(c):   # 다리와 몸에 가려 있던 뒷자락
            P['clothback'] = ('src', BASE + f"Keep ONLY this loose cloth of this {who}: " + '; '.join(T[n] for n in cloths(c)) + ". Remove everything else completely: head, hair, torso, all other clothes, both arms, hands, held objects, legs, shoes. "
                              "Where the body, arms and legs were covering it, paint the complete cloth as it really continues behind the body: " + c.get('clothBack', "it runs up behind the hips and joins at the back of the waist. If cloth is visible between the legs, the left and right pieces are one garment: paint one continuous back panel in unbroken folds "
                              "down to one continuous hem line. If plain background is visible between the legs, they are separate pieces: finish their inner edges and leave the space between them empty") + ". The outer silhouette and hem of the visible cloth stay exactly as in the picture." + HIDE)
        P['map_full'] = ('src', MAP + "Colours: " + '; '.join(col) + '.')
    if not os.path.exists('bg.png') and not c.get('bg'):
        P['bg'] = ('src', BASE + f"Remove this {who} completely with everything held or worn, plus the shadow on the floor. Paint the background that was hidden with full detail and the same light. No new person or silhouette. Everything outside the character stays identical.")
    return P

def main():
    args = sys.argv[1:]; val = lambda k, d: args[args.index(k) + 1] if k in args and args.index(k) + 1 < len(args) else d
    if not args or args[0].startswith('-'): sys.exit(__doc__)
    need(args[0], 'src.png', 'char.json'); os.chdir(args[0]); c = json.load(open('char.json', encoding='utf8')); src = Image.open('src.png').convert('RGB')
    if 'head' not in c: sys.exit('char.json 에 head(머리를 담는 정사각형 [x, y, 크기])를 적어야 합니다.')
    # 배경이 한 가지 색인 원화: 배경을 다시 그릴 필요가 없고, 가는 머리카락까지 배경색으로 가려낸다
    a = np.asarray(src).astype(int); edge = np.concatenate([a[:8].reshape(-1, 3), a[-8:].reshape(-1, 3), a[:, :8].reshape(-1, 3), a[:, -8:].reshape(-1, 3)]); tone = np.median(edge, 0); new = False
    if 'flat' not in c and not c.get('bg') and (abs(edge - tone).max(1) < 10).mean() > .85: c['flat'] = [int(v) for v in tone]; new = True; print('배경이 단색입니다: char.json 에 flat', c['flat'], '을 적었습니다.')
    if '--pad' in args:   # 무기나 옷자락이 그림 끝에 닿아 있으면 흔들릴 때 잘린다
        if not c.get('flat'): sys.exit('--pad 는 단색 배경에서만 됩니다. 배경이 있는 그림은 직접 넓혀 그리세요.')
        if os.path.exists('mask_full.png'): sys.exit('이미 재료 그림이 있어 여백을 줄 수 없습니다. 새 폴더에서 src.png 와 char.json 만으로 시작하세요.')
        l, t, r, b = (int(v) for v in val('--pad', '').split(',')); src.save('src_nopad.png'); o = Image.new('RGB', (src.width + l + r, src.height + t + b), tuple(c['flat'])); o.paste(src, (l, t)); src = o; src.save('src.png'); c['head'] = [c['head'][0] + l, c['head'][1] + t, c['head'][2]]; new = True; print('여백을 넣었습니다. 새 크기', src.size, '새 head', c['head'], '(원본은 src_nopad.png)')
    if c.get('flat') and not c.get('bg') and not os.path.exists('bg.png'): Image.new('RGB', src.size, tuple(c['flat'])).save('bg.png')
    if new: json.dump(c, open('char.json', 'w', encoding='utf8'), indent=1, ensure_ascii=False)
    x, y, s = c['head']; k = max(1, round(1200 / s))
    if x < 0 or y < 0 or x + s > src.width or y + s > src.height: sys.exit(f'head {c["head"]} 가 그림 {src.size} 밖으로 나갑니다.')
    src.crop((x, y, x + s, y + s)).resize((s * k, s * k), Image.LANCZOS).save('head_src.png')
    if not (os.path.exists('mask_head.png') and os.path.exists('mask_full.png')):
        print('윤곽 마스크를 뜹니다(처음 한 번은 모델 약 1GB 를 내려받습니다).', flush=True)
        try: from rembg import new_session, remove
        except ImportError: sys.exit('rembg 가 없습니다. 스킬 폴더에서 pip install -r requirements.txt 를 먼저 실행하세요.')
        se = new_session('birefnet-general')
        for f, m in (('src', 'mask_full'), ('head_src', 'mask_head')): remove(Image.open(f + '.png'), session=se, only_mask=True).convert('L').save(m + '.png')
    m = np.asarray(Image.open('mask_full.png')) > 128; ys, xs = np.where(m)
    if len(xs) == 0: sys.exit('그림에서 인물을 찾지 못했습니다. mask_full.png 를 보세요.')
    near = [n for n, v, lim in (('왼쪽', xs.min(), src.width), ('위', ys.min(), src.height), ('오른쪽', src.width - 1 - xs.max(), src.width)) if v < lim * .04]
    if near: print('주의:', ', '.join(near), '가장자리에 인물이 가깝습니다. 흔들릴 때 잘리면 새 폴더에서 --pad 왼쪽,위,오른쪽,아래 로 여백을 주세요.')
    todo = []
    for n, (base, text) in prompts(c).items():
        if c.get('screen') == 'green': text = text.replace('pure magenta colour #FF00FF', 'pure green colour #00FF00')   # 옷이 분홍·빨강일 때
        if '--no-draw' not in args and not os.path.exists(n + '.png'): todo.append((n, 'head_src.png' if base == 'head' else base + '.png', text))
    draw_all(todo, max(1, min(4, int(val('--jobs', 1)))))

if __name__ == '__main__': main()
