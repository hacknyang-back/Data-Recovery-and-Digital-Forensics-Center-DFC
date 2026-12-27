// app.py가 부른다: 켜져 있는 창에 붙어 화면을 옮기고, 화면 쪽에서만 알 수 있는 것을 답한다. 마지막 줄이 JSON.
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
const require = createRequire(fileURLToPath(new URL("../../tools/dev/playwright/", import.meta.url)));
const { chromium } = require("playwright");
const [port, what, ...args] = process.argv.slice(2);
const browser = await chromium.connectOverCDP(`http://127.0.0.1:${port}`);
const page = browser.contexts()[0].pages()[0];
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const say = (x) => { console.log(JSON.stringify(x)); process.exit(0); };
const post = (path, body) => page.evaluate(async ([p, b]) => (await fetch(p, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(b) })).json(), [path, body]);
const get = (path) => page.evaluate(async (p) => (await fetch(p)).json(), path);
const job = async (id) => { for (;;) { const j = await get(`/api/jobs/${id}`); if (!["queued", "running"].includes(j.status)) return j; await wait(100); } };

if (what === "ready") { await page.waitForSelector("#main *"); say({ ready: await page.evaluate(() => performance.now()) }); }
if (what === "paint") say({ paint: await page.evaluate(() => performance.getEntriesByName("first-contentful-paint")[0]?.startTime ?? 0) });

if (what === "prepare") {  // 사건 하나, 증거 둘. 작업마다 세 번 재서 가운데 값
  await page.waitForSelector("#main *");
  const cid = (await post("/api/cases", { name: "재는 사건" })).id, ev = [];
  for (const path of args) { const r = await post(`/api/cases/${cid}/evidence`, { path }); if (!r.id) throw Error(JSON.stringify(r)); await job(r.hash_job); ev.push(r.id); }
  const out = {};
  const timed = async (name, kind, params) => {
    const all = []; let last;
    for (let i = 0; i < 3; i++) { last = await job((await post("/api/jobs", { kind, case_id: cid, params })).id); if (last.status !== "done") throw Error(`${name}: ${last.message}`); all.push(+(last.updated - last.created).toFixed(2)); }
    out[name] = { seconds: [...all].sort((a, b) => a - b)[1], all }; return last;
  };
  out.partition_found = (await timed("partition_scan", "partition_scan", { evidence_id: ev[0] })).result.candidates.length;
  out.carve_found = (await timed("carve", "carve", { evidence_id: ev[0], types: ["jpg", "png", "gif", "pdf", "zip"] })).result.files.length;
  out.timeline_events = (await timed("timeline", "timeline", { evidence_ids: [ev[0]], evidence_id: ev[0] })).result.events;
  const fs = await get(`/api/evidence/${ev[0]}/fs`), off = fs.filesystems.find((f) => f.fs).offset, t = [];
  for (let i = 0; i < 3; i++) { const a = Date.now(); out.files_listed = (await get(`/api/evidence/${ev[0]}/files?offset=${off}`)).length; t.push((Date.now() - a) / 1000); }
  out.file_list = { seconds: t.sort((a, b) => a - b)[1], all: t };
  await page.evaluate(([c, e]) => { localStorage.setItem("dfc.case", c); localStorage.setItem("dfc.ev", e); localStorage.setItem("dfc.first", e); localStorage.setItem("dfc.home", location.href); }, [String(cid), String(ev[0])]);
  await page.evaluate((e) => localStorage.setItem("dfc.many", e), String(ev[1]));
  say(out);
}

if (what === "go") {
  const [name, shot] = args, home = page.url().split("#")[0];
  if (name === "blank" || name === "blank-again") await page.goto("about:blank");
  else {
    if (page.url() === "about:blank") await page.goBack();  // 열쇠가 든 주소는 처음 한 번만 쓰인다
    if (name === "bench") { await page.reload(); await page.evaluate(() => (location.hash = "/")); }
    if (name === "carving") {
      await page.evaluate(() => { localStorage.setItem("dfc.ev", localStorage.getItem("dfc.many")); location.hash = "/pro/carving"; });
      await page.reload();
      await page.getByRole("button", { name: /카빙 시작|Start carving/ }).click();
      await page.waitForSelector("button.panel img", { timeout: 300000 });
    } else if (name === "carving-end") {  // 결과를 끝까지 훑어본다
      const h = await page.evaluate(() => document.querySelector("main").scrollHeight);
      for (let y = 0; y < h; y += 1500) { await page.evaluate((y) => document.querySelector("main").scrollTo(0, y), y); await wait(60); }
    } else if (name !== "bench") await page.evaluate((n) => (location.hash = n === "after-carving" ? "/" : `/pro/${n}`), name);
  }
  await wait(6000);
  const cdp = await page.context().newCDPSession(page);
  await cdp.send("HeapProfiler.collectGarbage"); await wait(2000);
  const m = Object.fromEntries((await (await cdp.send("Performance.enable"), cdp.send("Performance.getMetrics"))).metrics.map((x) => [x.name, x.value]));
  const seen = { js_mb: +(m.JSHeapUsedSize / 2 ** 20).toFixed(1), nodes: m.Nodes, screen: await page.evaluate(() => document.querySelector("main")?.innerText.slice(0, 60) ?? "") };
  if (shot && !name.startsWith("blank")) await page.screenshot({ path: shot });  // 잰 다음에 찍는다
  say(seen);
}
throw Error(`모르는 일: ${what}`);
