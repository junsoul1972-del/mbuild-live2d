"""관절 인형 파츠를 자를 때 인물마다 같이 쓰는 도구. art/<인물>_rig/build.py 가 불러 쓴다."""
import json,os,sys
try:
    import numpy as np,cv2
    from PIL import Image
except ImportError as e: sys.exit(f'파이썬 패키지가 없습니다({e.name}). 스킬 폴더에서 pip install -r requirements.txt 를 먼저 실행하세요.')
for o_ in (sys.stdout,sys.stderr): o_.reconfigure(encoding='utf-8',errors='replace')   # 한글 윈도에서 출력을 파일로 넘겨도 깨지지 않게
def need(folder,*files):
    """있어야 할 파일을 확인하고, 없으면 무엇을 먼저 할지 알려 준다"""
    lost=[f for f in files if not os.path.exists(os.path.join(folder,f))]
    if lost: sys.exit(f'{folder} 에 {", ".join(lost)} 이(가) 없습니다. SKILL.md 의 순서(char.json → prep.py → cut.py → face.py)를 확인하세요.')
def codex(name,image,text):
    """Codex 로 그림 한 장. 나란히 그려도 서로의 파일을 건드리지 않게 저마다 빈 폴더에서 그린 뒤 가져온다.
    다른 그림 도구를 쓰려면 이 함수와 draw_all 의 설치 확인만 고친다(README 의 「다른 도구로 바꿔 쓰기」)"""
    import shutil,subprocess
    w=os.path.join('_draw',name);os.makedirs(w,exist_ok=True);shutil.copy(image,w)
    text+=f"\nSave the final image as {name}.png in the current directory. Generate exactly one image.\n"
    with open(f'p_{name}.txt','w',encoding='utf8') as p: p.write(text)
    with open(f'log_{name}.txt','w',encoding='utf8') as o:   # 윈도의 codex.cmd 는 파일 핸들을 읽지 못해 파이프로 넘긴다
        subprocess.run([shutil.which('codex'),'exec','--skip-git-repo-check','-s','workspace-write','-i',os.path.basename(image),'-'],input=text.encode(),stdout=o,stderr=subprocess.STDOUT,cwd=w)
    ok=os.path.exists(f'{w}/{name}.png')
    if ok: shutil.move(f'{w}/{name}.png',name+'.png');shutil.rmtree(w,ignore_errors=True)
    print(name,'ok' if ok else f'실패: log_{name}.txt 를 볼 것',flush=True);return ok
def draw_all(jobs,n):
    """[(이름, 바탕 그림, 주문)] 을 n장씩 나란히 그린다. 하나라도 실패하면 멈춘다"""
    import shutil
    from concurrent.futures import ThreadPoolExecutor
    if not jobs: return
    if '--prompts' in sys.argv:   # 부르는 AI 가 직접 그릴 때: 주문만 파일로 남긴다
        print('아래 그림을 직접 그려 저장하세요. 바탕 그림을 편집하는 방식이고, 시키지 않은 곳은 위치와 크기가 그대로여야 합니다. 폴더:',os.getcwd())
        for name,image,text in jobs:
            with open(f'p_{name}.txt','w',encoding='utf8') as p: p.write(text)
            print(f'- {name}.png ← 바탕 {image}, 주문 p_{name}.txt')
        sys.exit()
    if not shutil.which('codex'): sys.exit('Codex CLI 를 찾지 못했습니다. 설치하고 codex login 으로 로그인한 뒤 다시 실행하세요: https://github.com/openai/codex')
    with ThreadPoolExecutor(n) as pool: done=list(pool.map(lambda j:codex(*j),jobs))
    try: os.rmdir('_draw')
    except OSError: pass
    if not all(done): sys.exit('그리지 못한 그림이 있습니다. 로그를 보고 같은 명령을 다시 실행하면 빠진 것만 그립니다. Codex 안에서 돌리고 있다면 --prompts 로 주문만 뽑아 직접 그리세요.')
L=lambda f:np.asarray(Image.open(f).convert('RGB')).astype(np.float32)
key=lambda im:np.clip(1-(np.minimum(im[...,0],im[...,2])-im[...,1]-60)/110,0,1)      # 분홍 바탕 → 투명
smo=lambda a,b,v:(lambda t:t*t*(3-2*t))(np.clip((v-a)/(b-a),0,1))
def poly(shape,*p,soft=.6): return cv2.GaussianBlur(cv2.fillPoly(np.zeros(shape,np.uint8),[np.array(p)],1,cv2.LINE_AA).astype(np.float32),(0,0),soft)
def bleed(rgb,a,t=.92):
    """가장자리에 묻은 배경색을 안쪽 색으로 바꾼다"""
    solid=(a>t).astype(np.uint8);_,lab=cv2.distanceTransformWithLabels(1-solid,cv2.DIST_L2,5,labelType=cv2.DIST_LABEL_PIXEL)
    ys,xs=np.where(solid>0);idx=np.zeros(lab.max()+1,int);idx[lab[ys,xs]]=np.arange(len(ys));q=idx[lab];o=rgb.copy();e=solid==0;o[e]=rgb[ys[q[e]],xs[q[e]]];return o
def under(rgb,a,cover,n):
    """다른 파츠 밑으로 n칸 이어 그린다: 관절이 움직여도 틈이 벌어지지 않는다"""
    ext=(cv2.dilate((a>.5).astype(np.uint8),cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*n+1,)*2))>0)&(cover>.3)&(a<.95)
    f=cv2.inpaint(rgb.clip(0,255).astype(np.uint8),(ext|((a<.95)&(cv2.dilate(ext.astype(np.uint8),np.ones((5,5)))>0))).astype(np.uint8),5,cv2.INPAINT_TELEA).astype(np.float32)
    o=rgb.copy();o[ext]=f[ext];return o,np.maximum(a,cv2.GaussianBlur(ext.astype(np.float32),(0,0),.8)*ext)
def saver(out,rig,size):
    def save(n,rgb,a,rect=None):
        h,w=a.shape;rect=rect or (0,0,*size);ys,xs=np.where(a>.01);p=4;x0,x1,y0,y1=max(xs.min()-p,0),min(xs.max()+p+1,w),max(ys.min()-p,0),min(ys.max()+p+1,h)
        im=np.dstack([rgb.clip(0,255),a.clip(0,1)*255])[y0:y1,x0:x1].round().astype(np.uint8);Image.fromarray(im,'RGBA').save(f'{out}/{n}.webp',quality=92,alpha_quality=95,exact=True,method=5)
        s=rect[2]/w;rig['parts'].append(dict(name=n,rect=[round(rect[0]+x0*s,2),round(rect[1]+y0*s,2),round((x1-x0)*s,2),round((y1-y0)*s,2)]))
    return save
def board(out,rig,off,path):
    """검수판: 합친 그림 + 조각을 벌려 놓은 그림"""
    W,H=rig['size'];T=Image.new('RGBA',(W*2,H),(40,90,170,255))
    for ex in(0,1):
        for p in rig['parts']:
            if p['name']=='lid' and ex==0: continue
            im=Image.open(f"{out}/{p['name']}.webp");x,y,w,h=p['rect'];im=im.resize((round(w),round(h)),Image.LANCZOS);o=off.get(p['name'],(0,0)) if ex else (0,0);T.alpha_composite(im,(max(0,int(round(x))+o[0]+ex*W),max(0,int(round(y))+o[1])))
    T.convert('RGB').save(path,quality=92);print([p['name'] for p in rig['parts']])
