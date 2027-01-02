// node scripts/bench/academy.mjs LABEL=URL=PID ... : first screen, map and a lesson of servers that are running; median of 9 cold loads.
// Bytes are what went over the wire. Memory: the JavaScript heap after a collection, and the resident memory of the server (Linux).
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";
const { chromium } = createRequire(import.meta.url)("playwright");
const ROUTES = { home: "/edu/course", map: "/edu/course/map", lesson: "/edu/course/u01", workbench: "/" };
const med = (a) => [...a].sort((x, y) => x - y)[a.length >> 1];
const b = await chromium.launch(), out = {};
for (const arg of process.argv.slice(2)) {
  const [label, url, pid] = arg.split("=");
  out[label] = {};
  for (const [name, route] of Object.entries(ROUTES).filter(([n]) => n === "workbench" || !label.startsWith("0.6"))) {  // 0.6.0 has no course
    const runs = [];
    for (let i = 0; i < 9; i++) {
      const ctx = await b.newContext({ viewport: { width: 1440, height: 900 }, locale: "ko-KR" }), p = await ctx.newPage(), cdp = await ctx.newCDPSession(p);
      const urls = {}, size = {};
      await cdp.send("Network.enable");
      cdp.on("Network.responseReceived", (e) => { urls[e.requestId] = e.response.url; });
      cdp.on("Network.loadingFinished", (e) => { size[e.requestId] = e.encodedDataLength; });
      const t = performance.now();
      await p.goto(`${url}/#${route}`);
      await p.waitForFunction(() => { const m = document.querySelector("main"); return m?.querySelector("h1, h2") && !/불러오는 중/.test(m.innerText); });
      const ready = performance.now() - t;
      await p.waitForTimeout(700);
      await cdp.send("HeapProfiler.collectGarbage");
      const heap = (await cdp.send("Runtime.getHeapUsage")).usedSize;
      const sum = (f) => Object.entries(urls).reduce((n, [id, u]) => n + (f(u) ? size[id] ?? 0 : 0), 0);
      runs.push({ ready, all: sum(() => true), js: sum((u) => /\.js(\?|$)/.test(u)), course: sum((u) => u.includes("/api/academy")), heap, requests: Object.keys(urls).length,
        lessons: Object.values(urls).filter((u) => u.includes("/api/academy/units/")).length, buttons: await p.locator("main .btn.big").count(), nodes: await p.locator("main *").count() });
      await ctx.close();
    }
    out[label][name] = Object.fromEntries(Object.keys(runs[0]).map((k) => [k, Math.round(med(runs.map((r) => r[k])))]));
    out[label][name].range = [Math.round(Math.min(...runs.map((r) => r.ready))), Math.round(Math.max(...runs.map((r) => r.ready)))];
  }
  if (pid) out[label].serverMB = Math.round(readFileSync(`/proc/${pid}/status`, "utf8").match(/VmRSS:\s+(\d+)/)[1] / 1024);
}
await b.close();
console.log(JSON.stringify(out, null, 1));
