import type { GL, Program, Target, Tex } from "./gl";
/** 관절 인형(Live2D 방식). 원화를 파츠로 나눠 저마다의 축으로만 움직인다. 파츠 밖의 몸과 배경은 휘지 않는다.
 *  좌표는 원화 픽셀(왼쪽 위가 0,0). 다리는 고정, 파츠와 축은 scripts/cut.py 가 만든다. */
type V = [number, number];
type Joints = { neck: V; face: V; faceHalf: number; hip: number; chest: V; hairTop: number; hairTip: number; lid: { top: V[]; open: V[]; closed: V[] }; swordTip: V; grip?: V; swagger?: number; sway?: number; tempo?: number; hairGain?: number; armGain?: number; handGain?: Partial<Record<"L" | "R", number>>; breathe?: number; free?: ("L" | "R")[]; plantGain?: number; plant?: Partial<Record<"L" | "R", V>>; hairRound?: [V, number, number]; flows?: Record<string, Flow>; shoulderL: V; elbowL: V; wristL: V; shoulderR: V; elbowR: V; wristR: V; expr?: Expr };
/** 얼굴 파츠(scripts/face.py): 눈과 눈을 잇는 기울기, 눈동자 중심과 반지름, 눈썹·입의 중심, 입 너비의 반 */
type Expr = { tilt: number; eyes: { c: V; r: number }[]; room?: number; brows: V[]; mouth: V; half: number };
/** 한쪽이 붙어 있고 나머지가 날리는 것(머리띠, 옷자락, 술): root 에서 tip 쪽으로 갈수록 크게 물결친다 */
type Flow = { on: "head" | "body" | "hand"; part?: string; root: V; tip: V; amp: number; speed: number; still?: number; follow?: boolean };
type Part = { name: string; rect: [number, number, number, number] };
export type RigData = { size: V; joints: Joints; parts: Part[]; tex: Tex[] };
export const RIG_VS = `#version 300 es
in vec2 aPos; in vec2 aUv; uniform vec2 uSize; out vec2 vUv; void main(){ vUv=aUv; gl_Position=vec4(aPos.x/uSize.x*2.-1.,1.-aPos.y/uSize.y*2.,0.,1.); }`;
export const RIG_FS = `#version 300 es
precision highp float; in vec2 vUv; out vec4 o; uniform sampler2D uTex; uniform float uAlpha; void main(){ o=texture(uTex,vUv); o.a*=uAlpha; }`;
const curve = (c: V[], x: number) => { let i = 0; while (i < c.length - 2 && x > c[i + 1][0]) i++; const k = Math.max(0, Math.min(1, (x - c[i][0]) / (c[i + 1][0] - c[i][0]))); return c[i][1] + (c[i + 1][1] - c[i][1]) * k; };
const ss = (a: number, b: number, v: number) => { const k = Math.max(0, Math.min(1, (v - a) / (b - a))); return k * k * (3 - 2 * k); };
const rnd = (a: number, b: number) => a + Math.random() * (b - a);
const spin = (p: V, c: V, a: number): V => { const x = p[0] - c[0], y = p[1] - c[1], k = Math.cos(a), s = Math.sin(a); return [c[0] + x * k - y * s, c[1] + x * s + y * k]; };
/** 뼈 하나: a0-b0 에 붙은 점을 a1-b1 로 옮긴다 */
const bone = (p: V, a0: V, b0: V, a1: V, b1: V): V => { const r = Math.atan2(b1[1] - a1[1], b1[0] - a1[0]) - Math.atan2(b0[1] - a0[1], b0[0] - a0[0]), q = spin(p, a0, r); return [q[0] + a1[0] - a0[0], q[1] + a1[1] - a0[1]]; };

/** 표정: 웃는 눈(joy) · 처진 입(cold) · 눈썹 안쪽/바깥쪽 높이(픽셀, 얼굴 반너비 60 기준) · 눈꺼풀 · 눈동자 크기 · 놀라 벌린 입 */
type Look = { joy: number; cold: number; inner: number; outer: number; lid: number; iris: number; gape: number; down: number };
const CALM: Look = { joy: 0, cold: 0, inner: 0, outer: 0, lid: 0, iris: 1, gape: 0, down: 0 };
export const MOODS = {
  normal: CALM, joy: { ...CALM, joy: 1, inner: 1.5, outer: 2.5 }, angry: { ...CALM, cold: 1, inner: -6, outer: 2.5, lid: 0.24 },
  sad: { ...CALM, cold: 1, inner: 5, outer: -3.5, lid: 0.3, down: 0.5 }, surprise: { ...CALM, inner: 4, outer: 4, iris: 0.86, gape: 0.6 },
} satisfies Record<string, Look>;
export type Mood = keyof typeof MOODS;

export class Rig {
  blink = 0;
  /** 움직임 강도. 1이 만든 그대로, 0이면 원화 자세로 멈추고 눈만 깜빡인다 */
  power = 1;
  mood: Mood = "normal"; private ex: Look = { ...CALM }; private gaze: V = [0, 0]; private glance: V = [0, 0]; private glanceAt = 0; private talkEnd = -1; private syl = 0; private wide = 1; private mouth = 0; private wideTo = 1; private mouthTo = 0;
  /** 몇 초 동안 말하는 입 모양. 0이면 바로 다문다 */
  say(sec: number) { this.talkEnd = sec > 0 ? this.t + sec : -1; }
  get talking() { return this.t < this.talkEnd; }
  /** 눈꺼풀이 내려온 정도: 깜빡임 · 표정 · 웃는 눈 가운데 가장 많이 감은 것 */
  private get shut() { return Math.max(this.blink, this.ex.lid, ss(0, 0.5, this.ex.joy)); }
  private t = rnd(0, 20); private breath = 0; private look: V = [0, 0]; private want: V = [0, 0]; private tilt = 0; private lean = 0; private turn = 1; private next = 1.5; private bt = -1; private gust = 0; private breeze = 3;
  private hair = [0, 1, 2, 3].map(() => ({ x: 0, v: 0 })); private headX = 0; private swing = [0, 0, 0]; private sword = 0; private roll = 0; private bob = 0; private nod = 0; private heft: V = [0, 0]; private beat = 0;
  private vao: WebGLVertexArrayObject; private buf: WebGLBuffer; private idx: WebGLBuffer;
  private static NX = 14; private static NY = 16; private arr = new Float32Array((Rig.NX + 1) * (Rig.NY + 1) * 4);
  constructor(private g: GL, private prog: Program) {
    const gl = g.gl, { NX, NY } = Rig, id: number[] = []; this.vao = gl.createVertexArray()!; this.buf = gl.createBuffer()!; this.idx = gl.createBuffer()!; gl.bindVertexArray(this.vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.buf); gl.bufferData(gl.ARRAY_BUFFER, this.arr.byteLength, gl.DYNAMIC_DRAW); const uv = gl.getAttribLocation(prog.p, "aUv"); gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 16, 0); gl.enableVertexAttribArray(uv); gl.vertexAttribPointer(uv, 2, gl.FLOAT, false, 16, 8);
    for (let j = 0; j < NY; j++) for (let i = 0; i < NX; i++) { const a = j * (NX + 1) + i, b = a + NX + 1; id.push(a, a + 1, b, b, a + 1, b + 1); }
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, this.idx); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(id), gl.STATIC_DRAW); gl.bindVertexArray(null);
  }
  /** 짧은 공개 컷에서 감지 않도록 첫 깜빡임을 미룬다 */
  meet(first = 1.6) { this.next = this.t + first; this.bt = -1; this.blink = 0; this.breeze = this.t + first + 1; }
  blow(p: number) { this.gust = Math.max(this.gust, p); }
  step(dt: number, mouse: number[], swagger = 0, tempo = 1) {
    const t = (this.t += dt), go = (a: number, b: number, k: number) => a + (b - a) * (1 - Math.exp(-dt * k));
    const s = (t % 4.2) / 4.2; this.breath = s < 0.42 ? 0.5 - 0.5 * Math.cos((s / 0.42) * Math.PI) : 0.5 + 0.5 * Math.cos(((s - 0.42) / 0.58) * Math.PI);
    if (t > this.turn) { this.turn = t + rnd(2.4, 5); this.want = [rnd(-1, 1), rnd(-0.7, 0.7)]; }
    const on = mouse[2] ?? 0; // 마우스를 쫓는 중이면 눈이 먼저, 고개가 뒤따른다. 아니면 이따금 다른 곳을 본다
    this.look = [go(this.look[0], this.want[0] * 0.6 * (1 - on * 0.7) + mouse[0] * (1.6 + on * 0.9), 2 + on), go(this.look[1], this.want[1] * 0.5 * (1 - on * 0.7) - mouse[1] * (1.2 + on * 0.6), 2 + on)];
    if (t > this.glanceAt) { this.glanceAt = t + rnd(1.1, 3.4); this.glance = Math.random() < 0.45 ? [0, 0] : [rnd(-0.55, 0.55), rnd(-0.3, 0.3)]; }
    const gx = on ? mouse[0] : this.glance[0], gy = (on ? -mouse[1] : this.glance[1]) + this.ex.down, gl = Math.max(1, Math.hypot(gx, gy)); this.gaze = [go(this.gaze[0], gx / gl, 16), go(this.gaze[1], gy / gl, 16)];
    const M = MOODS[this.mood]; for (const k in M) this.ex[k as keyof Look] = go(this.ex[k as keyof Look], M[k as keyof Look], 9);
    // 말하기: 음절마다 벌어지는 크기와 입 너비가 달라지고, 사이사이 다문다
    if (this.talking && t > this.syl) { this.syl = t + rnd(0.09, 0.19); this.mouthTo = this.mouthTo > 0.3 && Math.random() < 0.45 ? rnd(0, 0.15) : rnd(0.4, 1); this.wideTo = rnd(0.72, 1.04); }
    if (!this.talking) { this.mouthTo = 0; this.wideTo = 1; } this.mouth = go(this.mouth, Math.max(this.mouthTo, this.talking ? 0 : this.ex.gape), 22); this.wide = go(this.wide, this.talking ? this.wideTo : 1 - this.ex.gape * 0.62, 14);
    this.tilt = go(this.tilt, this.look[0] * 0.02 + Math.sin(t * 0.62) * 0.014, 2.4); this.lean = Math.sin(t * 0.52) * 2.2 + Math.sin(t * 0.31 + 1) * 1.2;
    if (t > this.breeze) { this.breeze = t + rnd(5, 9); this.blow(rnd(0.35, 0.6)); } this.gust *= Math.exp(-dt * 0.9);
    // 팔: 몸이 움직인 뒤 어깨 → 팔꿈치 → 손목 차례로 늦게 따라온다
    const sw = (k: number) => Math.sin(t * 0.9 - k * 0.75) + 0.4 * Math.sin(t * 1.47 - k * 0.9 + 1), g = 1 + this.gust * 0.3;
    this.swing = [sw(0) * 0.0115 * g, sw(1) * 0.017 * g, sw(2) * 0.024 * g]; this.sword = (Math.sin(t * 0.71 + 0.5) + 0.35 * Math.sin(t * 1.13)) * 0.0072 * g;
    // 건들거림: 어깨가 좌우로 기울며 박자마다 살짝 내려앉고, 고개 → 칼이 차례로 늦게 따라온다. 박자와 폭이 조금씩 달라져 기계처럼 보이지 않는다
    this.beat += dt * tempo * (2.35 + 0.3 * Math.sin(t * 0.37)); const b0 = this.beat, W = swagger * (0.82 + 0.18 * Math.sin(t * 0.53 + 2));
    this.lean += W * 8 * (Math.sin(b0) + 0.18 * Math.sin(b0 * 2 + 0.6)); this.roll = W * 0.024 * Math.sin(b0 - 0.35); this.bob = W * 3.5 * (0.5 - 0.5 * Math.cos(b0 * 2 - 0.3)); this.nod = W * (0.05 * Math.sin(b0 - 1) + 0.014 * Math.sin(b0 * 2 - 1.2)); this.heft = [W * 0.02 * Math.sin(b0 - 1.1), W * 5 * Math.sin(b0 * 2 - 1.1)];
    // 머리카락: 고개가 움직인 만큼 뒤처졌다가 용수철처럼 돌아온다
    const hx = this.lean + (this.tilt + this.nod + this.roll) * 120 + this.look[0] * 2, dv = hx - this.headX; this.headX = hx;
    this.hair.forEach((h, i) => { const wind = (Math.sin(t * 1.5 - i * 0.8) + 0.5 * Math.sin(t * 2.6 - i * 1.3)) * (3 + this.gust * 3) + this.gust * 7; for (let n = 0; n < 2; n++) { const d = dt / 2; h.v += ((wind - h.x) * 38 - h.v * 5.5) * d; h.x += h.v * d; } h.x -= dv * 0.9; });
    if (this.bt < 0 && t > this.next) this.bt = 0;
    if (this.bt >= 0) { const b = (this.bt += dt); this.blink = b < 0.1 ? ss(0, 0.1, b) : b < 0.15 ? 1 : 1 - ss(0.15, 0.36, b); if (b > 0.36) { this.bt = -1; this.blink = 0; this.next = t + (Math.random() < 0.12 ? 0.25 : rnd(2.6, 6)); } } // 빨리 감고 천천히 뜬다
  }
  /** 파츠마다 점 하나를 어디로 옮기는지. 관절마다 제 축으로만 돈다 */
  private mover(J: Joints): Record<string, (p: V) => V> {
    const B = this.breath * (J.breathe ?? 1), body = (p: V): V => { const up = 1 - ss(J.chest[1] - 40, J.hip, p[1]), c = Math.exp(-(((p[1] - J.chest[1]) / 60) ** 2)), q = this.roll ? spin(p, [J.chest[0], J.hip], this.roll * up) : p; return [q[0] + this.lean * (J.sway ?? 1) * up + (p[0] - J.chest[0]) * 0.008 * B * c, q[1] + (this.bob - 1.8 * B) * up]; };
    const nk = body(J.neck), [lx, ly] = this.look, F = J.face;
    const head = (p: V, depth: number): V => { const r = (p[0] - F[0]) / J.faceHalf, b = Math.max(0, 1 - r * r * 0.7), q = spin([p[0] + lx * 1.5 * depth * b, p[1] + ly * 1.1 * depth], J.neck, this.tilt + this.nod + this.roll * 0.4); return [q[0] + nk[0] - J.neck[0] + lx * 0.8, q[1] + nk[1] - J.neck[1]]; };
    const strand = (p: V, k: number): V => { const w = Math.max(0, Math.min(1.15, (p[1] - J.hairTop) / (J.hairTip - J.hairTop))) ** 1.7 * k * (J.hairGain ?? 1), f = Math.max(0, Math.min(2.999, ((p[0] - F[0]) / J.faceHalf) * 0.9 + 1.5)), i = Math.floor(f), x = this.hair[i].x + (this.hair[i + 1].x - this.hair[i].x) * (f - i); return [p[0] + x * w, p[1] - Math.abs(x) * w * 0.12]; };
    // 눈꺼풀: 감은 눈 그림의 속눈썹 선을 뜬 눈의 선까지 끌어올렸다가 내린다
    const lid = (p: V): V => { const c = curve(J.lid.closed, p[0]), y = c + (curve(J.lid.open, p[0]) - c) * (1 - this.shut), T = curve(J.lid.top, p[0]); return [p[0], p[1] <= T ? p[1] : p[1] <= c ? T + ((p[1] - T) * (y - T)) / (c - T) : y + (p[1] - c) * (0.45 + 0.55 * this.shut)]; };
    const sL = body(J.shoulderL), wL = spin(J.wristL, J.swordTip, this.sword), mid = (i: 0 | 1) => J.elbowL[i] + (sL[i] - J.shoulderL[i] + wL[i] - J.wristL[i]) / 2, eL: V = [mid(0), mid(1)];
    const [a, b, c] = this.swing, sR = body(J.shoulderR), up = (p: V): V => { const q = spin(p, J.shoulderR, a); return [q[0] + sR[0] - J.shoulderR[0], q[1] + sR[1] - J.shoulderR[1]]; }, fore = (p: V) => up(spin(p, J.elbowR, b)), hand = (p: V) => fore(spin(p, J.wristR, c));
    const out: Record<string, (p: V) => V> = {};
    for (const s of J.free ?? []) { // 늘어뜨린 팔: 어깨 → 팔꿈치 → 손목이 차례로 늦게 흔들린다. 두 팔은 박자를 어긋나게
      const [S, E, W] = [J[`shoulder${s}`], J[`elbow${s}`], J[`wrist${s}`]], S1 = body(S), o = s === "L" ? 2.1 : 0, g = (1 + this.gust * 0.3) * (J.armGain ?? 1), sw = (k: number) => Math.sin(this.t * 0.9 - o - k * 0.75) + 0.4 * Math.sin(this.t * 1.47 - o - k * 0.9 + 1), [a, b, c] = [sw(0) * 0.0115 * g, sw(1) * 0.017 * g, sw(2) * 0.024 * g * (J.handGain?.[s] ?? 1)];
      const T = J.plant?.[s]; if (T) { // 바닥에 짚은 무기: 끝을 축으로 몸을 따라 기울고, 팔은 어깨와 손목 사이를 잇는다
        const r = this.sword * (J.plantGain ?? J.armGain ?? 1) + (this.lean * 0.6) / Math.hypot(W[0] - T[0], W[1] - T[1]), hold = (p: V) => spin(p, T, r), W1 = hold(W), E1: V = [E[0] + (S1[0] - S[0] + W1[0] - W[0]) / 2, E[1] + (S1[1] - S[1] + W1[1] - W[1]) / 2];
        out[`upper${s}`] = (p) => bone(p, S, E, S1, E1); out[`fore${s}`] = (p) => bone(p, E, W, E1, W1); out[`hand${s}`] = hold; continue;
      }
      const up = (p: V): V => { const q = spin(p, S, a); return [q[0] + S1[0] - S[0], q[1] + S1[1] - S[1]]; }, fore = (p: V) => up(spin(p, E, b)); out[`upper${s}`] = up; out[`fore${s}`] = fore; out[`hand${s}`] = (p) => fore(spin(p, W, c));
    }
    if (J.grip) { // 두 손으로 칼을 쥔 자세: 칼과 두 손이 한 덩어리로 움직이고 두 팔이 따라간다
      const G = J.grip, s = this.sword * 1.5 + this.heft[0], gx = this.lean * 0.55 + this.roll * 130 + this.swing[1] * 70, gy = this.swing[0] * 130 - 1.2 * this.breath + this.bob * 0.6 + this.heft[1], hold = (p: V): V => { const q = spin(p, G, s); return [q[0] + gx, q[1] + gy]; };
      const arm = (S: V, E: V, W: V) => { const S1 = body(S), W1 = hold(W), E1: V = [E[0] + (S1[0] - S[0] + W1[0] - W[0]) / 2, E[1] + (S1[1] - S[1] + W1[1] - W[1]) / 2]; return [(p: V) => bone(p, S, E, S1, E1), (p: V) => bone(p, E, W, E1, W1)]; };
      [out.upperL, out.foreL] = arm(J.shoulderL, J.elbowL, J.wristL); [out.upperR, out.foreR] = arm(J.shoulderR, J.elbowR, J.wristR); out.handL = hold;
    }
    if (J.hairRound) { // 짧은 머리: 뿌리는 머리에 붙어 있고 끝으로 갈수록 흔들린다
      const [C, r0, r1] = J.hairRound, tip = (p: V): V => { const w = ss(r0, r1, Math.hypot(p[0] - C[0], p[1] - C[1])), f = Math.max(0, Math.min(2.999, ((p[0] - C[0]) / r1) * 1.5 + 1.5)), i = Math.floor(f), x = (this.hair[i].x + (this.hair[i + 1].x - this.hair[i].x) * (f - i)) * w; return [p[0] + x * 0.55, p[1] - Math.abs(x) * 0.1 + (p[0] < C[0] ? -x : x) * 0.16]; };
      out.head = (p) => head(tip(p), 1);
    }
    for (const [n, F1] of Object.entries(J.flows ?? {})) {
      const dx = F1.tip[0] - F1.root[0], dy = F1.tip[1] - F1.root[1], L = Math.hypot(dx, dy), ux = dx / L, uy = dy / L, on = F1.on === "head" ? (p: V) => head(p, 1) : F1.on === "hand" ? out[F1.part ?? "handL"] : body, base = on(F1.root), t = this.t * F1.speed;
      out[n] = (p) => { const u = Math.max(0, Math.min(1.2, (((p[0] - F1.root[0]) * ux + (p[1] - F1.root[1]) * uy) / L - (F1.still ?? 0)) / (1 - (F1.still ?? 0)))), a = F1.amp * u ** 1.4 * (Math.sin(t - u * 2.6) + 0.4 * Math.sin(t * 1.7 - u * 4 + 1)) * (1 + this.gust * 0.9) - F1.amp * 0.6 * this.gust * u; const q: V = F1.follow ? on(p) : [p[0] + base[0] - F1.root[0], p[1] + base[1] - F1.root[1]]; return [q[0] - uy * a, q[1] + ux * a]; };  // follow: 붙은 것을 점마다 따라간다(바닥에 끌리는 자락은 바닥에 남는다)
    }
    const all: Record<string, (p: V) => V> = { body, back: (p) => head(strand(p, 0.8), -0.6), head: (p) => head(p, 1), lid: (p) => head(p, 1), side: (p) => head(strand(p, 1), 1.35), rear: (p) => head(strand(p, 1), 1.35), hair: (p) => head(strand(p, 1), 1.35), upperL: (p) => bone(p, J.shoulderL, J.elbowL, sL, eL), foreL: (p) => bone(p, J.elbowL, J.wristL, eL, wL), handL: (p) => spin(p, J.swordTip, this.sword), upperR: up, foreR: fore, handR: hand, ...out };
    // 강도: 원화 자세에서 옮겨 간 만큼만 키우거나 줄인다. 모든 파츠에 같은 배율이라 관절이 벌어지지 않고, 고정된 발은 그대로다. 눈꺼풀이 내려오는 폭은 바꾸지 않는다
    const k = this.power, scale = (f: (p: V) => V) => (p: V): V => { const r = f(p); return [p[0] + (r[0] - p[0]) * k, p[1] + (r[1] - p[1]) * k]; };
    for (const n in all) all[n] = scale(all[n]); const face = all.lid; all.tip = all.hair; all.lid = all.lidlow = (p) => face(lid(p));
    if (J.expr) { // 얼굴 파츠: 기울어진 얼굴의 가로(u)·세로(v)로 먼저 움직인 뒤 고개를 따라간다
      const X = J.expr, [cs, sn] = [Math.cos(X.tilt), Math.sin(X.tilt)], F1 = J.faceHalf / 60, e = this.ex, at = (c: V, f: (u: number, v: number) => V) => (p: V): V => { const x = p[0] - c[0], y = p[1] - c[1], [u, v] = f(x * cs + y * sn, -x * sn + y * cs); return face([c[0] + u * cs - v * sn, c[1] + u * sn + v * cs]); };
      const calm = Math.min(1, k), gu = (this.gaze[0] * cs + this.gaze[1] * sn) * calm, gv = (-this.gaze[0] * sn + this.gaze[1] * cs) * calm;
      X.eyes.forEach((E, i) => { all[`iris${"LR"[i]}`] = at(E.c, (u, v) => [u * e.iris + gu * E.r * 0.36, v * e.iris + gv * E.r * 0.2]); });
      X.brows.forEach((c, i) => { const s = i ? 1 : -1, beat = this.talking ? this.mouth * 0.8 : 0; all[`brow${"LR"[i]}`] = at(c, (u, v) => { const o = Math.max(0, Math.min(1, 0.5 + (u * s) / (X.half * 1.4))); const d = (e.inner * (1 - o) + e.outer * o + beat - this.shut * (1 - e.joy) * 0.8) * F1; return [u, v - (d > 0 ? d * (X.room ?? 1) : d)]; }); });
      const lip = (n: string, open: number, wide: number) => { all[n] = at(X.mouth, (u, v) => [u * wide, v * open]); }; // 투명하게 섞지 않고 위아래로 벌어진다
      lip("mouth", 1, 1); lip("talk", 0.22 + 0.86 * this.mouth, this.wide); lip("cold", 1, 1); lip("joy", (this.talking ? 0.4 + 0.65 * this.mouth : 1) * (0.3 + 0.7 * e.joy), 0.85 + 0.15 * e.joy); all.white = all.eyejoy = face;
    }
    return all;
  }
  /** 표정에 따라 켜고 끄는 파츠의 진하기. 나머지는 늘 1 */
  private shown(n: string) {
    const e = this.ex, j = ss(0.35, 0.6, e.joy), c = ss(0.4, 0.65, e.cold), o = ss(0.05, 0.16, this.mouth);
    return n === "tip" ? 1 - ss(0, 0.16, this.shut) : n === "lid" ? ss(0, 0.16, this.shut) : n === "lidlow" ? ss(0.72, 0.95, this.shut) : n === "eyejoy" ? ss(0.5, 0.75, e.joy) : n === "joy" ? j : n === "talk" ? o * (1 - j) : n === "cold" ? c * (1 - o) * (1 - j) : n === "mouth" ? (1 - c) * (1 - o) * (1 - j) : 1;
  }
  draw(d: RigData, out: Target) {
    const gl = this.g.gl, { NX, NY } = Rig, A = this.arr, mv = this.mover(d.joints); gl.bindFramebuffer(gl.FRAMEBUFFER, out.fbo); gl.viewport(0, 0, out.w, out.h); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
    gl.enable(gl.BLEND); gl.blendFuncSeparate(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA, gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    d.parts.forEach((p, n) => {
      const alpha = this.shown(p.name); if (alpha <= 0) return; const f = mv[p.name], [x, y, w, h] = p.rect; let o = 0;
      for (let j = 0; j <= NY; j++) for (let i = 0; i <= NX; i++) { const u = i / NX, v = j / NY, q = f([x + w * u, y + h * v]); A[o++] = q[0]; A[o++] = q[1]; A[o++] = u; A[o++] = 1 - v; }
      this.g.use(this.prog, out, { uTex: d.tex[n], uSize: d.size, uAlpha: alpha });
      gl.bindVertexArray(this.vao); gl.bindBuffer(gl.ARRAY_BUFFER, this.buf); gl.bufferSubData(gl.ARRAY_BUFFER, 0, A); gl.drawElements(gl.TRIANGLES, NX * NY * 6, gl.UNSIGNED_SHORT, 0);
    });
    gl.disable(gl.BLEND); gl.bindVertexArray(null);
  }
}
