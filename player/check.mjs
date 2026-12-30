// 검수: 관절 양 끝 확대, 얼굴과 깜빡임, 40초 동안 움직인 픽셀, 오류 수. node check.mjs <키 ...> [--power 2] → check/<키>_joints.jpg, check/<키>_face.jpg
import { chromium } from "playwright-core"; import { createServer } from "vite"; import fs from "node:fs";
const sv = await createServer({ server: { host: "127.0.0.1", port: 0 }, logLevel: "error" }); await sv.listen(); const url = `http://127.0.0.1:${sv.httpServer.address().port}/`;
const at = process.argv.indexOf("--power"), power = at > 0 ? Number(process.argv[at + 1]) : 1, keys = process.argv.slice(2).filter((_, i) => at < 0 || (i + 2 !== at && i + 2 !== at + 1)), tag = power === 1 ? "" : `_p${power * 100}`; // 강도를 올려도 틈이 없는지 볼 때
const b = await chromium.launch({ channel: "chrome", args: ["--enable-gpu", "--ignore-gpu-blocklist"] }); fs.mkdirSync("check", { recursive: true }); let bad = 0;
for (const k of keys) {
  const p = await b.newPage(), errs = []; p.on("pageerror", (e) => errs.push(String(e))); p.on("console", (m) => m.type() === "error" && errs.push(m.text().slice(0, 600)));
  await p.goto(`${url}?manual&key=${k}`); await p.waitForFunction("window.demo", null, { timeout: 30000 }).catch((e) => errs.push(String(e))); if (errs.length) { console.log(k, "오류", errs[0]); bad++; continue; }
  const o = await p.evaluate((power) => {
    const { rig: L, data: d, draw } = demo, J = d.joints, cv = document.getElementById("cv"), K = cv.width / d.size[0], F = J.faceHalf, W = J.swagger ?? 0, go = {}; L.power = power;
    for (let i = 0; i < 2400; i++) { L.step(1 / 60, [0, 0], J.swagger, J.tempo); const m = L.mover(J); for (const { name, rect: [x, y, w, h] } of d.parts) for (const [n, q] of [["위", [x + w / 2, y + h * 0.1]], ["아래", [x + w / 2, y + h * 0.95]]]) { const r = m[name](q), a = (go[`${name} ${n}`] ??= [1e9, -1e9, 1e9, -1e9]); a[0] = Math.min(a[0], r[0]); a[1] = Math.max(a[1], r[0]); a[2] = Math.min(a[2], r[1]); a[3] = Math.max(a[3], r[1]); } }
    const pose = (e, bl) => { L.t = 10 + e * 1.75; L.gust = e ? 0.6 : 0; L.tilt = e * 0.05; L.look = [e * 2, e]; L.lean = e * 3.4 + e * W * 9; L.roll = e * W * 0.024; L.bob = Math.abs(e * W) * 3.5; L.nod = e * W * 0.055; L.heft = [e * W * 0.02, e * W * 5]; L.swing = [e * 0.018, e * 0.026, e * 0.036]; L.sword = e * 0.011; L.hair.forEach((h) => (h.x = e * 16)); L.breath = e < 0 ? 0 : 1; L.blink = bl; draw(); };
    const sheet = (nx, ny, Z) => { const c = document.createElement("canvas"); c.width = nx * Z; c.height = ny * Z; const x = c.getContext("2d"); return { put: ([X, Y, r], i, j) => x.drawImage(cv, (X - r) * K, (Y - r) * K, 2 * r * K, 2 * r * K, i * Z, j * Z, Z, Z), url: () => c.toDataURL("image/jpeg", 0.92) }; };
    const cuts = [[d.size[0] / 2, d.size[1] / 2, d.size[1] / 2], [...J.neck, F * 3], [...J.chest, F * 5]]; for (const s of ["L", "R"]) if (J[`elbow${s}`][1]) for (const n of ["shoulder", "elbow", "wrist"]) cuts.push([...J[n + s], F * 2.6]);
    const A = sheet(cuts.length, 3, 480), B = sheet(3, 2, 640), f = [J.face[0], J.face[1], F * 2.1]; [-1, 0, 1].forEach((e, j) => { pose(e, e ? 0 : 1); cuts.forEach((c, i) => A.put(c, i, j)); }); [-1, 0, 1].forEach((e, i) => { pose(e, 0); B.put(f, i, 0); }); [0.35, 0.7, 1].forEach((v, i) => { pose(0, v); B.put(f, i, 1); });
    let c = null; if (J.expr) { // 얼굴 파츠: 시선 네 방향, 표정, 말하는 입
      const X = sheet(5, 3, 480), g = [J.face[0], J.face[1], F * 1.5], calm = { joy: 0, cold: 0, inner: 0, outer: 0, lid: 0, iris: 1, gape: 0, down: 0 }, put = (i, j) => { draw(); X.put(g, i, j); }; pose(0, 0); L.ex = { ...calm }; L.mouth = 0; L.wide = 1;
      [[0, 0], [-1, 0], [1, 0], [0, -1], [0, 1]].forEach((v, i) => { L.gaze = v; put(i, 0); }); L.gaze = [0, 0];
      ["normal", "joy", "angry", "sad", "surprise"].forEach((m, i) => { L.mood = m; L.talkEnd = -1; for (let n = 0; n < 90; n++) L.step(1 / 60, [0, 0, 1], 0, 0); L.blink = 0; put(i, 1); }); L.mood = "normal"; pose(0, 0); L.ex = { ...calm };
      [0.08, 0.35, 0.7, 1].forEach((v, i) => { L.mouth = v; L.wide = [1, 0.8, 0.9, 1.04][i]; put(i, 2); }); L.ex = { ...calm, joy: 0.45 }; L.mouth = 0; put(4, 2); c = X.url(); }
    return { go, a: A.url(), b: B.url(), c }; }, power);
  for (const [n, u] of [["joints", o.a], ["face", o.b], ["expr", o.c]].filter((v) => v[1])) fs.writeFileSync(`check/${k}_${n}${tag}.jpg`, Buffer.from(u.split(",")[1], "base64"));
  console.log(`${k} 오류 ${errs.length}\n` + Object.entries(o.go).map(([n, a]) => `  ${n}: 가로 ${(a[1] - a[0]).toFixed(0)} · 세로 ${(a[3] - a[2]).toFixed(0)}`).join("\n")); bad += errs.length; await p.close();
}
await b.close(); await sv.close(); process.exit(bad ? 1 : 0);
