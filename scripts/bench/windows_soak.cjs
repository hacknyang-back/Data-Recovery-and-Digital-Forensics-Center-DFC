// Synthetic app session. Receives the one-use local URL over stdin, never prints it.
const assert = require("node:assert/strict");
const { setTimeout: pause } = require("node:timers/promises");
const { createHash } = require("node:crypto");
const { readFileSync } = require("node:fs");

async function exercise({url, image, seconds, engine}) {
  const browser = await require("playwright")[engine].launch();
  try {
    const ctx = await browser.newContext({ viewport: { width: 1366, height: 768 }, reducedMotion: "reduce" });
    const errors = [];
    ctx.on("page", p => p.on("pageerror", e => errors.push(e.message)));
    const page = await ctx.newPage();
    const start = performance.now();
    const elapsed = () => Math.round(performance.now() - start);
    await page.goto(url);
    await page.locator(".shell").waitFor();
    const shell = elapsed();
    await page.locator('a[href="#/edu/course"]').first().click();
    await page.locator("main .btn.big").waitFor();
    const interactive = elapsed();
    const cdp = engine === "chromium" ? await ctx.newCDPSession(page) : null;
    const call = async (path, data) => {
      const response = await ctx.request.fetch(new URL("/api/" + path, url).href, {
        method: data ? "POST" : "GET", data, failOnStatusCode: true
      });
      try { return await response.json(); } finally { await response.dispose(); }
    };
    const cid = (await call("cases", {name: "Synthetic session"})).id;
    const ev = await call("cases/" + cid + "/evidence", {path: image});
    const wait = async (id, status = "done") => {
      const deadline = elapsed() + 60000;
      for (;;) {
        const j = await call("jobs/" + id);
        if (!["queued","running"].includes(j.status)) {
          assert.equal(j.status, status, j.message);
          return j.result;
        }
        assert(elapsed() < deadline, "job timeout");
        await pause(80);
      }
    };
    await wait(ev.hash_job);
    const params = { evidence_id: ev.id, offset: 1048576 };
    const submit = async (kind, other = {}) => (await call("jobs", {
      kind, case_id: cid, params: {...params, ...other}
    })).id;
    await page.evaluate(([cid, eid]) => {
      localStorage.setItem("dfc.case", cid);
      localStorage.setItem("dfc.ev", eid);
    }, [cid, ev.id]);
    if (process.env.DFC_TEST_LAYOUT === "1") await require("./windows_layout.cjs")(browser, url, cid, ev.id);
    const other = await ctx.newPage();
    await other.goto(new URL("/#/edu/course/u01", url).href);
    await other.locator(".step").first().waitFor();
    const go = async hash => page.evaluate(h => location.hash = h, hash);
    await page.reload();
    const map = page.waitForResponse(r => r.url().includes("/blockmap?"));
    const readStart = elapsed();
    await go("/pro/disk");
    await page.locator("main .vrow").first().waitFor();
    const first = elapsed() - readStart;
    const response = await map;
    assert(response.ok());
    await response.finished();
    console.log(JSON.stringify({shell, interactive, first, map:elapsed() - readStart}));
    if (process.env.DFC_TEST_STARTUP === "1") return;
    if (process.env.DFC_TEST_LIST === "1") {
      const table = page.locator("main .vt").first();
      const input = page.getByPlaceholder(/경로 필터|Filter path/);
      const column = table.locator(".file-sort").first();
      const selected = table.locator(".vrow").filter({hasText:"F098765"}).first();
      const stats = [];
      for (let i = 0; i < 3; i++) {
        const begin = elapsed();
        await input.fill("F098765");
        await selected.waitFor();
        const search = elapsed() - begin;
        await selected.click();
        await table.locator(".vrow.sel").waitFor();
        await input.fill("");
        await page.waitForFunction(() => document.querySelector("main .vt")?.scrollHeight > 2500000);
        const start = elapsed();
        if (await column.count()) {
          await column.click();
          await table.locator(".vrow.sel").filter({hasText:"F098765"}).waitFor();
          await page.waitForFunction(() => {
            const t = document.querySelector("main .vt");
            const r = t.querySelector(".vrow.sel")?.getBoundingClientRect();
            return r && r.top >= t.getBoundingClientRect().top && r.bottom <= t.getBoundingClientRect().bottom;
          });
        }
        const sort = await column.count() ? elapsed() - start : null;
        const count = await table.locator(".vrow").count();
        assert(count > 0 && count < 80);
        const scrolled = await table.evaluate(async t => {
          const begin = performance.now();
          for (let k=0;k<25;k++) {
            t.scrollTop = t.scrollHeight*k/24;
            await new Promise(r => requestAnimationFrame(r));
          }
          return Math.round(performance.now()-begin);
        });
        stats.push({search,sort,count,scrolled});
      }
      assert.deepEqual(errors, []);
      console.log(JSON.stringify({stats}));
      return;
    }
    const deleted = await call("evidence/" + ev.id + "/deleted?offset=1048576");
    const inode = deleted.find(d => d.grade === "A" && d.size >= 256).inode;
    const continuous = process.env.DFC_TEST_CONTINUOUS === "1";
    const processSession = continuous ? await browser.newBrowserCDPSession() : null;
    const browserPid = async () => (await processSession.send("SystemInfo.getProcessInfo")).processInfo
      .find(p => p.type === "browser").id;
    const pid = continuous ? await browserPid() : null;
    if (continuous) {
      assert(pid > 0);
      console.log(JSON.stringify({browser_pid:pid, before_heap:(await cdp.send("Runtime.getHeapUsage")).usedSize}));
    }
    const runStart = elapsed();
    let cycle = 0;
    do {
      const t = elapsed();
      await go("/pro/disk");
      const input = page.locator('main input[type="search"]').first();
      await input.fill("F000101");
      const row = page.locator("main .vrow").filter({hasText:"F000101"}).first();
      await row.waitFor();
      const response = page.waitForResponse(r => r.url().includes("preview=true"));
      await row.press("Enter");
      assert.equal((await (await response).body()).length, 256);
      await page.locator("main .full-path").first().waitFor();
      await input.fill("");
      await input.press("Tab");
      const column = page.locator(".file-sort").first();
      assert(await column.evaluate(e => e === document.activeElement && e.matches(":focus-visible")));
      await column.press("Enter");
      await page.locator(".file-sort").nth(1).click();
      await go("/pro/deleted");
      const deletedRow = page.locator("main .vrow").filter({has: page.locator('input[type="checkbox"]')}).first();
      await deletedRow.waitFor();
      await deletedRow.click();
      await page.locator("main .full-path").first().waitFor();
      const id = await submit("recover_deleted");
      const twin = await submit("recover_deleted");
      assert.equal(id, twin);
      const stop = elapsed();
      await call("jobs/" + id + "/cancel", {});
      await wait(id, "cancelled");
      const cancel = elapsed() - stop;
      await wait(await submit("recover_deleted", {inodes:[99999999]}), "failed");
      const a = elapsed();
      const files = (await wait(await submit("recover_deleted", {inodes:[inode]}))).files;
      const recover = elapsed() - a;
      assert.equal(files.length, 1);
      const bytes = readFileSync(files[0].out);
      assert.equal(createHash("sha256").update(bytes).digest("hex"), files[0].sha256);
      const v = elapsed();
      assert.equal((await wait(await submit("hash_evidence"))).verify, true);
      const verify = elapsed() - v;
      const r = elapsed();
      const report = await ctx.request.get(new URL("/api/cases/" + cid + "/report.html", url).href);
      assert(report.ok() && (await report.text()).includes("Synthetic session"));
      await report.dispose();
      const reportMs = elapsed() - r;
      if (cycle % 5 === 0) {
        const found = await wait(await submit("partition_scan"));
        assert(found.candidates.length && found.testdisk?.length && !found.testdisk[0].error);
        await other.reload();
        await other.locator(".step").first().waitFor();
      }
      if (continuous && cycle === 20 && process.env.DFC_TEST_DRAIN === "1") {
        await go("/pro/case");
        await page.getByRole("tab", {name:/작업|Jobs/}).click();
        const older = page.getByRole("button", {name:/이전 작업|Older jobs/});
        const newer = page.getByRole("button", {name:/더 최근 작업|Newer jobs/});
        await older.waitFor();
        const ids = page.locator("main .panel span.muted").filter({hasText:/^#\d+$/});
        const top = await ids.allTextContents();
        assert.equal(top.length, 50);
        await older.click();
        await page.waitForFunction(() => {
          const count = [...document.querySelectorAll("main .panel span.muted")]
            .filter(e => /^#\d+$/.test(e.textContent)).length;
          return count > 0 && count < 50;
        });
        const rest = await ids.allTextContents();
        assert(rest.length && rest.every(id => !top.includes(id)));
        await newer.click();
        await page.waitForFunction(() => [...document.querySelectorAll("main .panel span.muted")]
          .filter(e => /^#\d+$/.test(e.textContent)).length === 50);
        assert.deepEqual(await ids.allTextContents(), top);
        console.log(JSON.stringify({history_pages:[top.length, rest.length]}));
      }
      await go("/edu/course");
      await page.locator("main .btn.big").waitFor();
      assert.equal((await call("academy/map")).done, 0);
      assert.deepEqual(errors, []);
      const heap = cdp ? (await cdp.send("Runtime.getHeapUsage")).usedSize : null;
      console.log(JSON.stringify({cycle: ++cycle, ms:elapsed()-t, cancel, recover, verify, reportMs, heap}));
      // Pace the workstation. Every interval includes analysis, UI, recovery, cancellation and a report.
      if (seconds >= 10) await pause(Math.max(0, 5000 - (elapsed()-t)));
    } while (elapsed() - runStart < seconds * 1000);
    if (continuous) {
      const activeMs = elapsed() - runStart;
      assert.equal(await browserPid(), pid);
      assert.equal(ctx.pages().length, 2);
      await page.goto(new URL("/#/edu/course", url).href);
      await page.locator("main .btn.big").waitFor();
      await pause(3000);
      assert.deepEqual(errors, []);
      // Idle time is outside activeMs. Observe natural recovery without forcing GC or restarting.
      if (process.env.DFC_TEST_DRAIN === "1") {
        console.log(JSON.stringify({idle_start:true, activeMs, heap_start:(await cdp.send("Runtime.getHeapUsage")).usedSize}));
        await pause(60000);
        assert.equal(await browserPid(), pid);
        assert.deepEqual(errors, []);
        console.log(JSON.stringify({idle_end:true, heap_end:(await cdp.send("Runtime.getHeapUsage")).usedSize}));
      }
      console.log(JSON.stringify({browser_pid:pid, cycles:cycle, activeMs,
        after_navigation_heap:(await cdp.send("Runtime.getHeapUsage")).usedSize}));
    }
  } finally { await browser.close(); }
}
exercise(JSON.parse(readFileSync(0,"utf8"))).catch(e => {console.error(String(e).replace(/\?key=[^\s]+/g, ""));process.exitCode=1;});
