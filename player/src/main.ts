import { GL, type Target, type Tex } from "./gl";
import { MOODS, type Mood, Rig, RIG_FS, RIG_VS, type RigData } from "./rig";
/** 인물 한 명을 배경 위에 세운다. ?key=<키> 로 고르고, ?manual 이면 스스로 돌지 않는다(검수용) */
const q = new URLSearchParams(location.search), keys = Object.keys(import.meta.glob("../public/rig/*/rig.json")).map((p) => p.split("/").at(-2)!), key = keys.includes(q.get("key")!) ? q.get("key")! : keys[0], cv = document.getElementById("cv") as HTMLCanvasElement, who = document.getElementById("who") as HTMLSelectElement;
who.append(...keys.map((k) => new Option(k, k, false, k === key))); who.onchange = () => (location.search = `?key=${who.value}`);
if (!key) { document.body.innerHTML = '<p style="color:#efe6d8;font:16px/1.7 system-ui;padding:40px;max-width:36em">아직 인물이 없습니다. <code>scripts/cut.py</code>의 내보낼 폴더를 <code>player/public/rig/&lt;키&gt;</code>로 주고 이 페이지를 새로 고치세요.</p>'; throw new Error("public/rig 에 인물이 없습니다"); }
const g = new GL(cv), prog = g.program(RIG_FS, RIG_VS), rig = new Rig(g, prog), mix = g.program(`#version 300 es
precision highp float; in vec2 vUv; out vec4 o; uniform sampler2D uBg, uDoll; void main(){ vec4 d=texture(uDoll,vUv); o=vec4(texture(uBg,vUv).rgb*(1.-d.a)+d.rgb,1.); }`);
const tex = async (n: string): Promise<Tex> => g.image(await createImageBitmap(await (await fetch(`rig/${key}/${n}.webp`)).blob(), { imageOrientation: "flipY", premultiplyAlpha: "none" }));
const json = await (await fetch(`rig/${key}/rig.json`)).json(), bg = await tex("bg"), data: RigData = { ...json, tex: await Promise.all(json.parts.map((p: { name: string }) => tex(p.name))) };
const k = q.has("manual") ? 2 : 1.3333, [W, H] = json.size.map((v: number) => Math.round(v * k)); cv.width = W; cv.height = H;
const doll: Target = g.target(W, H), mouse = [0, 0, 0], draw = () => { g.gl.disable(g.gl.BLEND); rig.draw(data, doll); g.draw(mix, null, { uBg: bg, uDoll: doll }); };
// 시선: 화면 한가운데가 아니라 얼굴에서 마우스 쪽을 본다. 마우스가 나가거나 한참 멈추면 스스로 둘러본다
let moved = -1e9; const wide = (v: number) => Math.tanh(v * 1.4), clear = () => { moved = -1e9; };
addEventListener("pointermove", (e) => { const b = cv.getBoundingClientRect(), s = Math.min(b.width / json.size[0], b.height / json.size[1]), [fx, fy] = data.joints.face, x = b.left + (b.width - json.size[0] * s) / 2 + fx * s, y = b.top + (b.height - json.size[1] * s) / 2 + fy * s, R = innerHeight * 0.45; mouse[0] = wide((e.clientX - x) / R); mouse[1] = -wide((e.clientY - y) / R); moved = performance.now(); });
document.documentElement.addEventListener("pointerleave", clear); addEventListener("blur", clear);
// 표정과 말하기 단추: 얼굴 파츠가 있는 인물에게만 보인다
if (data.joints.expr) {
  const box = document.getElementById("moods")!, names: Record<Mood, string> = { normal: "기본", joy: "기쁨", angry: "언짢음", sad: "슬픔", surprise: "놀람" }; box.hidden = false;
  const bs = (Object.keys(MOODS) as Mood[]).map((m) => { const b = document.createElement("button"); b.type = "button"; b.textContent = names[m]; b.setAttribute("aria-pressed", String(m === rig.mood)); b.onclick = () => { rig.mood = m; bs.forEach((o) => o.setAttribute("aria-pressed", String(o === b))); }; return b; });
  const talk = document.createElement("button"); talk.type = "button"; talk.id = "say"; talk.textContent = "말하기"; talk.onclick = () => rig.say(rig.talking ? 0 : 4); box.append(...bs, talk);
}
// 움직임 강도 막대. 인물마다 기억하고, 끌어도 튀지 않게 천천히 따라간다
const bar = document.getElementById("power") as HTMLInputElement, num = document.getElementById("powerNum") as HTMLOutputElement, slot = `power:${key}`; let want = 1;
const set = (v: number, keep = true) => { want = v / 100; bar.value = String(v); num.value = `${v}%`; bar.setAttribute("aria-valuetext", `${v}%`); if (keep) try { localStorage.setItem(slot, String(v)); } catch { /* 저장이 막혀 있으면 기억만 하지 않는다 */ } };
let saved: string | null = null; try { saved = localStorage.getItem(slot); } catch { /* 위와 같다 */ } const v0 = Number(saved); set(saved !== null && v0 >= 0 && v0 <= Number(bar.max) ? v0 : 100, false); if (!q.has("manual")) rig.power = want;
bar.oninput = () => set(Number(bar.value)); document.getElementById("powerReset")!.onclick = () => set(100);
Object.assign(window, { demo: { rig, data, draw } });
if (!q.has("manual")) { let last = performance.now(); const loop = (now: number) => { const dt = Math.min((now - last) / 1000, 0.05); rig.power += (want - rig.power) * (1 - Math.exp(-dt * 6)); mouse[2] += ((now - moved < 6000 ? 1 : 0) - mouse[2]) * (1 - Math.exp(-dt * 5)); rig.step(dt, mouse[2] > 0.02 ? mouse : [0, 0, 0], data.joints.swagger, data.joints.tempo); last = now; draw(); requestAnimationFrame(loop); }; requestAnimationFrame(loop); }
