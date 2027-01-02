// Drives the built screens in Playwright. Called by test_ui.py: node ui_check.cjs <url> <setup.json>. Prints one JSON object.
const engine = require("playwright")[process.env.DFC_TEST_BROWSER || "chromium"];
const [url, setupFile] = process.argv.slice(2);
const S = JSON.parse(require("fs").readFileSync(setupFile, "utf8"));
const out = { problems: [], pages: 0, facts: {} };
const bad = (where, what) => out.problems.push(`${where}: ${what}`);
const check = (where, ok, what) => { if (!ok) bad(where, what); };

async function open(browser, state = {}, extra = {}) {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 850 }, locale: "ko-KR", acceptDownloads: true, ...extra });
  await ctx.addInitScript((s) => { if (!sessionStorage.getItem("set")) { sessionStorage.setItem("set", "1"); for (const [k, v] of Object.entries(s)) localStorage.setItem("dfc." + k, v); } },
    Object.fromEntries(Object.entries(state).map(([k, v]) => [k, String(v)])));
  const page = await ctx.newPage();
  page.setDefaultTimeout(12000);
  page.at = "start";
  page.on("pageerror", (e) => bad(page.at, `script error: ${e.message}`));
  page.on("console", (m) => { if (m.type() === "error") bad(page.at, `console: ${m.text()}`); });
  page.on("response", (r) => { if (r.status() >= 400 && !page.expectError) bad(page.at, `${r.status()} ${r.url()}`); });
  let busy = 0, last = Date.now();
  page.on("request", () => { busy++; last = Date.now(); });
  for (const e of ["requestfinished", "requestfailed"]) page.on(e, () => { busy--; last = Date.now(); });
  const quiet = async () => { const end = Date.now() + 12000; while ((busy > 0 || Date.now() - last < 120) && Date.now() < end) await page.waitForTimeout(30); return busy <= 0; };
  page.go = async (hash, name) => {
    page.at = name ?? hash;
    await page.waitForSelector(".shell");
    // After reload WebKit can still expose the previous heading until the hashchange handler runs.
    await page.evaluate(async h => {
      if (location.hash !== "#" + h) {
        const changed = new Promise(resolve => addEventListener("hashchange", resolve, {once: true}));
        location.hash = h;
        await changed;
      }
      await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    }, hash);
    last = Date.now();
    await page.waitForSelector("main h1, main h2", { timeout: 15000 });
    check(page.at, await quiet(), "still loading after 12 s");
    await page.waitForSelector("main h1, main h2", { timeout: 15000 });
  };
  await page.goto(S.open);
  await page.waitForSelector(".shell");
  return page;
}

const LAYOUT = { classic: "classic", ember: "ember", arena: "ember", dense: "classic" };  // what lies below each look
// Every screen, in both languages and all eight modes, with a real disk image and a PCAP
async function sweep(browser, [design, theme, lang]) {
  const page = await open(browser, { design, theme, lang, case: S.case, ev: S.disk, learn: "true" });
  for (const a of S.areas) {
    if (a === "network") await page.evaluate((v) => localStorage.setItem("dfc.ev", v), String(S.pcap));
    const name = `${a} ${design}/${theme}/${lang}`;
    if (a === "network") await page.reload();
    await page.go(S.href[a], name);
    // A finished network request does not mean that the lazy screen has committed its data to the DOM.
    await page.waitForFunction(win => document.querySelector("main h1, main h2")?.innerText
      && document.querySelector("main").innerText.trim().length > 40 && !!document.querySelector(".win") === win, S.win);
    const r = await page.evaluate(() => ({ nav: ((n) => n.scrollWidth - n.clientWidth)(document.querySelector(".side nav")),
      flat: [...document.querySelectorAll("textarea")].filter((x) => x.rows > 1 && x.offsetHeight && x.offsetHeight < 45).length, over: document.documentElement.scrollWidth - innerWidth, text: document.querySelector("main").innerText.trim().length,
      head: document.querySelector("main h1, main h2").innerText, lang: document.documentElement.lang, d: { ...document.documentElement.dataset }, win: !!document.querySelector(".win"),
      nameless: [...document.querySelectorAll("button, a[href], input, textarea, select")].filter((e) => e.offsetParent && !(e.innerText?.trim() || e.ariaLabel || e.title || e.placeholder || e.labels?.length || e.querySelector("title"))).map((e) => e.outerHTML.slice(0, 120)) }));
    check(name, r.over <= 1, `${r.over}px wider than the window`);
    check(name, r.nav <= 0, `the menu can be moved sideways by ${r.nav}px`);
    check(name, r.flat === 0, `${r.flat} text boxes are one line high`);
    check(name, r.text > 40 && r.head, "empty screen");
    check(name, r.lang === lang && r.d.theme === theme && r.d.design === LAYOUT[design] && (r.d.skin ?? "") === (LAYOUT[design] === design ? "" : design), `wrong mode ${JSON.stringify([r.lang, r.d])}`);
    check(name, r.win === S.win, `Windows badge: ${r.win}`);
    check(name, !r.nameless.length, `controls without a name: ${r.nameless.slice(0, 3)}`);
    if (lang === "en") check(name, !/[가-힣]/.test(r.head.replace("화면 시험", "")), `Korean heading: ${r.head}`);
    out.pages++;
    if (a === "network") { await page.evaluate((v) => localStorage.setItem("dfc.ev", v), String(S.disk)); await page.reload(); }
  }
  await page.context().close();
}

const FLOWS = {
  async "case workspace"(b) {
    const p = await open(b);
    await p.go("/cases");
    await p.getByLabel("새 사건 이름").fill("화면에서 만든 사건");
    await p.getByRole("button", { name: "사건 만들기" }).click();
    let hashed = false;  // the hash of a large image takes minutes: it is not there yet until the page has been told that the job is done
    await p.route(/\/api\/jobs\/\d+$/, async (r) => { const a = await r.fetch(), j = await a.json(); if (j.kind === "hash_evidence" && j.status === "done") hashed = true; await r.fulfill({ response: a, json: j }); });
    await p.route(/\/api\/cases\/\d+$/, async (r) => { const a = await r.fetch(), c = await a.json(); if (!hashed) for (const e of c.evidence ?? []) e.sha256 = null; await r.fulfill({ response: a, json: c }); });
    await p.getByLabel("증거 경로").fill(S.file);
    await p.getByRole("button", { name: "등록" }).click();
    await p.getByText(`SHA-256 ${S.fileSha}`).waitFor();
    p.expectError = true;  // a path that does not exist: said next to the field, nothing breaks
    const before = out.problems.length;
    await p.getByLabel("증거 경로").fill("/no/such/file.dd");
    await p.getByRole("button", { name: "등록" }).click();
    await p.locator(".err").waitFor();
    out.problems.splice(before);  // the browser logs the 404 itself
    p.expectError = false;
    await p.getByRole("tab", { name: /메모·결론/ }).click();
    await p.getByLabel("메모", { exact: true }).fill("HOLIDAY.JPG 확인");
    await p.getByRole("button", { name: "메모 추가" }).click();
    await p.locator("main .panel p").getByText("HOLIDAY.JPG 확인").waitFor();  // the saved one: the words are in the text box before that
    await p.getByLabel("사건 검색").fill("holiday");
    await p.getByRole("button", { name: "검색", exact: true }).click();
    await p.getByText(/검색 결과 [1-9]/).waitFor();
    const text = await p.locator("main table").first().innerText();
    check(p.at, /HOLIDAY\.JPG/.test(text) && /note/.test(text) && /삭제됨/.test(text), `search result: ${text.slice(0, 200)}`);
    await p.getByRole("tab", { name: /감사 기록/ }).click();
    await p.getByText("evidence.add").first().waitFor();
    await p.reload();
    await p.locator("header").getByText("화면에서 만든 사건").waitFor();  // still selected after a reload
  },
  async media(b) {
    const p = await open(b, { case: S.case, ev: S.disk });
    await p.go("/pro/media");
    const pics = p.locator("main button img");
    await pics.first().waitFor();
    const n = await pics.count();
    for (let i = 0; i < n; i++) await pics.nth(i).scrollIntoViewIfNeeded();
    await p.waitForFunction(() => [...document.querySelectorAll("main button img")].every((x) => x.complete));
    const width = await pics.evaluateAll((l) => l.map((x) => x.naturalWidth));
    check(p.at, n === S.pictures, `${n} pictures on the screen, ${S.pictures} in the results`);
    check(p.at, width.every((w) => w > 0), `not drawn: ${width}`);
    await pics.first().click();
    await p.getByText(`1/${n}`).waitFor();
    await p.keyboard.press("ArrowRight");
    await p.getByText(`2/${n}`).waitFor();
    const [d] = await Promise.all([p.waitForEvent("download"), p.locator(".overlay a[download]").click()]);
    const sha = require("crypto").createHash("sha256").update(require("fs").readFileSync(await d.path())).digest("hex");
    check(p.at, (await p.locator(".overlay").innerText()).includes(sha), "the downloaded picture is not the one described");
    await p.getByLabel("close").click();
    await p.getByRole("radio", { name: "카빙" }).click();
    await p.waitForFunction((k) => document.querySelectorAll("main button img").length === k, S.carved);
  },
  // A finished job's card goes away after 12 s. It must not take along the card of a job started since: that image's hash would never show.
  async "two images in a row"(b) {
    const p = await open(b);
    await p.go("/cases");
    await p.getByLabel("새 사건 이름").fill("이미지 둘");
    await p.getByRole("button", { name: "사건 만들기" }).click();
    const seen = [];
    let hold = true;  // the second hash takes longer than the first card stays
    await p.route(/\/api\/jobs\/\d+$/, async (r) => {
      const a = await r.fetch(), j = await a.json();
      if (j.kind === "hash_evidence" && !seen.includes(j.id)) seen.push(j.id);
      if (hold && j.id === seen[1]) j.status = "running";
      await r.fulfill({ response: a, json: j });
    });
    await p.route(/\/api\/cases\/\d+$/, async (r) => { const a = await r.fetch(), c = await a.json(); if (hold && c.evidence?.[1]) for (const e of c.evidence) if (e.id === Math.max(...c.evidence.map((x) => x.id))) e.sha256 = null; await r.fulfill({ response: a, json: c }); });
    const hashes = p.getByText(`SHA-256 ${S.fileSha}`), add = async () => { await p.getByLabel("증거 경로").fill(S.file); await p.getByRole("button", { name: "등록" }).click(); };
    await add();
    await hashes.first().waitFor();
    await add();
    await p.getByText("SHA-256 …").waitFor();
    await p.waitForTimeout(13000);
    check(p.at, seen.length === 2 && (await p.locator(".dock .card").count()) === 1, `${await p.locator(".dock .card").count()} cards for the one job that still runs`);
    hold = false;
    await hashes.nth(1).waitFor();
  },
  // What was found in one disk must not stand under the name of another.
  async "another evidence"(b) {
    const p = await open(b);
    const post = (path, body) => p.evaluate(async ([u, d]) => (await fetch(u, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(d) })).json(), [path, body]);
    const cid = (await post("/api/cases", { name: "증거 둘" })).id, ev = [];
    for (const label of ["첫째 디스크", "둘째 디스크"]) ev.push((await post(`/api/cases/${cid}/evidence`, { path: S.file, label })).id);
    check(p.at, ev[0] && ev[1] && ev[0] !== ev[1], `evidence: ${ev}`);
    await p.evaluate(([c, e]) => { localStorage.setItem("dfc.case", c); localStorage.setItem("dfc.ev", e); }, [cid, ev[0]].map(String));
    await p.reload();
    const choose = async (label) => { await p.locator("header").getByText(/디스크/).first().click(); await p.locator(".ctx-pop .item", { hasText: label }).click(); await p.locator("header").getByText(label).waitFor(); };
    for (const [hash, start, found] of [["/pro/carving", "카빙 시작", "main button.panel img"], ["/pro/partition", "손실 파티션 스캔", "main .tbl tbody tr, main .vrow"]]) {
      await p.go(hash);
      const n = () => p.locator(found).count(), none = await n();
      await p.getByRole("button", { name: start }).click();
      await p.locator("main .panel .bar.ok").first().waitFor();
      await p.waitForTimeout(300);
      const first = await n();
      await choose("둘째 디스크");
      await p.waitForTimeout(300);
      check(hash, !(await p.locator("main .panel .bar.ok").count()) && (await n()) === none, "the results of another disk are still shown");
      await choose("첫째 디스크");
      await p.locator("main .panel .bar.ok").first().waitFor();
      await p.waitForTimeout(300);
      check(hash, (await n()) === first && (hash !== "/pro/carving" || first > 0), `results are not back: ${await n()} of ${first}`);
    }
    // While the new evidence is being read, the list of the old one is gone: "recover" would have sent its file numbers to the new one.
    await p.go("/pro/deleted");
    const rows = p.locator("main .vrow, main tbody tr");
    await rows.first().waitFor();
    const before = await rows.count();
    await p.route(new RegExp(`/api/evidence/${ev[1]}/`), async (r) => { await new Promise((f) => setTimeout(f, 1200)); await r.continue().catch(() => {}); });
    await choose("둘째 디스크");
    await p.waitForTimeout(200);
    check("/pro/deleted", !(await rows.count()), "the files of another disk are still listed");
    await rows.first().waitFor();
    check("/pro/deleted", (await rows.count()) === before, `${await rows.count()} rows of ${before}`);
  },
  async timeline(b) {
    const p = await open(b, { case: S.case, ev: S.disk });
    await p.go("/pro/timeline");
    const box = p.getByLabel("설명 검색");
    await box.fill("HOLIDAY");
    await p.waitForFunction(() => { const r = [...document.querySelectorAll("main .vrow")]; return r.length && r.every((x) => /HOLIDAY/i.test(x.innerText)); });
    await box.fill("no such event");
    await p.waitForTimeout(600);
    check(p.at, await box.isVisible(), "the search box is gone after an empty result");
    await box.fill("");
    const [d] = await Promise.all([p.waitForEvent("download"), p.getByRole("link", { name: "CSV" }).click()]);
    const lines = require("fs").readFileSync(await d.path(), "utf8").trim().split("\n").length - 1;
    check(p.at, lines === S.events, `${lines} lines in the CSV, ${S.events} events`);
  },
  async reports(b) {
    const p = await open(b, { case: S.case });
    await p.go("/pro/reports");
    await p.frameLocator("iframe[title=report]").getByText("사건 보고서 / Case Report").waitFor();
    const r = await p.context().newPage();
    await r.goto(`${url}/api/cases/${S.case}/report.html`);
    if (engine.name() === "chromium") {
      const pdf = await r.pdf({ format: "A4" });
      check(p.at, pdf.subarray(0, 5).toString() === "%PDF-" && pdf.length > 20000, `PDF of ${pdf.length} bytes`);
    } else {
      // Playwright can print to PDF only on Chromium. Exercise the print stylesheet on the other engines.
      await r.emulateMedia({media: "print"});
      await r.getByText("사건 보고서 / Case Report").waitFor();
      check(p.at, await r.evaluate(() => matchMedia("print").matches), "print styles inactive");
    }
    check(p.at, await r.evaluate(() => document.documentElement.scrollWidth <= innerWidth), "the report is wider than the page");
  },
  async "language, theme, palette, Learn Mode"(b) {
    let p = await open(b, { theme: "light", case: S.case, ev: S.disk });
    await p.go("/pro/deleted");
    const learn = () => p.locator("main .learn").count();
    check(p.at, (await learn()) === 0, "explanations shown although Learn Mode is off");
    await p.locator("header button[aria-pressed]").first().click();
    check(p.at, (await learn()) > 0, "Learn Mode shows nothing");
    await p.getByRole("button", { name: "EN", exact: true }).click();
    await p.getByRole("button", { name: "Toggle theme" }).click();
    for (const [name, want] of [["Ember", "en,dark,ember,"], ["Arena", "en,dark,ember,arena"], ["One screen", "en,dark,classic,dense"], ["Classic", "en,dark,classic,"]]) {
      await p.locator(".looks-btn").click();
      const box = await p.locator(".looks-pop").evaluate((e) => ((r, s) => [r.left - s.left, s.right - r.right])(e.getBoundingClientRect(), e.closest(".side").getBoundingClientRect()));
      check(p.at, Math.min(...box) >= 0, `the list of looks is cut off: ${box}`);
      await p.getByRole("radio", { name, exact: true }).click();
      await p.waitForFunction((n) => document.querySelector(".looks-btn").innerText.trim() === n, name);
      await p.reload();
      await p.waitForSelector(".shell");
      const d = await p.evaluate(() => { const h = document.documentElement; return [h.lang, h.dataset.theme, h.dataset.design, h.dataset.skin ?? ""]; });
      check(p.at, d.join() === want, `not kept after a reload: ${d}`);
    }
    // Use a new cache for fault injection. Firefox can reuse Arena from the preceding theme test.
    await p.context().close();
    p = await open(b, { lang: "en", theme: "dark", design: "classic", case: S.case, ev: S.disk });
    await p.go("/pro/deleted");
    p.expectError = true;  // the file of a look is missing: the page stays, and says so
    const before = out.problems.length;
    await p.route(/look-arena.*\.css/, (r) => r.fulfill({ status: 404, body: "" }));
    await p.locator(".looks-btn").click();
    await p.getByRole("radio", { name: "Arena", exact: true }).click();
    await p.locator(".looks-pop [role=alert]").waitFor();
    out.problems.splice(before);
    check(p.at, await p.evaluate(() => !document.documentElement.dataset.skin && localStorage.getItem("dfc.design") === "classic"), "a look without its file was worn");
    await p.keyboard.press("Escape");
    p.expectError = false;
    await p.keyboard.press("Control+k");
    await p.keyboard.type("Hex");
    await p.keyboard.press("Enter");
    await p.waitForFunction(() => location.hash === "#/pro/hex");
    await p.keyboard.press("/");
    await p.locator(".palette").waitFor();
    await p.keyboard.press("Escape");
    check(p.at, !(await p.locator(".palette").count()), "Escape does not close the palette");
  },
  async "easy: deleted photos"(b) {
    const p = await open(b);
    await p.go("/edu/easy/e-undelete-photos");
    await p.getByRole("button", { name: "연습용 USB 이미지로 해 보기" }).click();
    const next = () => p.getByRole("button", { name: /다음/ }).last().click();
    await p.getByText("추천 순서").waitFor();
    const early = [];  // while the list is on its way, the next two steps say so, not that there is nothing
    await p.route(/\/deleted\?offset=/, async (r) => { early.push(await p.locator("main .panel").first().innerText()); await new Promise((f) => setTimeout(f, 500)); early.push(await p.locator("main .panel").first().innerText()); await r.continue().catch(() => {}); });
    await next(); await next();
    await p.locator("main table tbody tr").first().waitFor();
    check(p.at, early.length && !early.some((x) => /보이지 않아요|지워진 사진: 0/.test(x)), `said before the list was read: ${early}`);
    await next();
    // Slow on purpose: a job or a case that has to be read shows in what the screen does meanwhile. Not "main img": that is the cat.
    await p.route(/\/api\/(jobs|cases)\/\d+$/, async (r) => { await new Promise((f) => setTimeout(f, 700)); await r.continue().catch(() => {}); });
    await p.evaluate(() => { const n = window.shown = []; new MutationObserver(() => { const k = document.querySelectorAll("main .panel img").length; if (n.at(-1) !== k) n.push(k); }).observe(document.body, { childList: true, subtree: true }); });
    await p.getByRole("button", { name: /장 되살리기/ }).click();
    await p.getByText(/완료/).first().waitFor();
    await next();
    await p.locator("main .panel img").first().waitFor();
    await p.waitForTimeout(1500);
    const shown = await p.evaluate(() => window.shown);  // once there, the pictures stay
    check(p.at, shown.slice(shown.findIndex((k) => k > 0)).every((k) => k > 0), `pictures came and went: ${shown}`);
    await p.getByRole("button", { name: /이전/ }).last().click();
    await p.getByRole("button", { name: /장 되살리기/ }).waitFor();
    await next();
    await p.locator("main .panel img").first().waitFor();
    await p.reload();  // opened anew: the job comes from the case and its files are read
    for (let k = 0; k < 5; k++) await next();  // to the last step, at once
    await p.locator("main .panel img").first().waitFor();
    await p.waitForFunction(() => [...document.querySelectorAll("main .panel img")].every((x) => x.complete && x.naturalWidth > 0));
    out.facts.easy = await p.locator("main .panel img").count();
    check(p.at, out.facts.easy > 0, "no recovered picture at the end");
  },
  // The copy is what the next steps work on, but not one with a warning: evidence is never written to again, so registering it would
  // end the chance to continue it when the source is connected anew.
  async "easy: copy of a USB stick"(b) {
    for (const doubtful of [false, true]) {
      const p = await open(b);
      if (doubtful) await p.route(/\/api\/jobs\/\d+$/, async (route) => {
        const r = await route.fetch(), j = await r.json();
        if (j.kind === "image" && j.result) { j.result.source_match = false; j.result.limits = ["the hash differs"]; j.gaps = 1; }
        await route.fulfill({ response: r, json: j });
      });
      await p.go("/edu/easy/e-dead-usb", `easy copy, doubtful: ${doubtful}`);
      await p.getByRole("button", { name: "연습용 USB 이미지로 해 보기" }).click();
      await p.getByText("추천 순서").waitFor();
      await p.getByRole("button", { name: /다음/ }).last().click();
      const evidence = () => p.evaluate(async () => { const c = localStorage.getItem("dfc.case"), r = await (await fetch(`/api/cases/${c}`)).json(); return [r.evidence.length, localStorage.getItem("dfc.ev")]; });
      const [n, ev] = await evidence();
      await p.getByRole("button", { name: "복제본 만들기" }).click();
      await p.getByText(doubtful ? "확인이 필요한 복제본이라" : "다음 단계부터는 이 복제본으로").waitFor();
      await p.waitForTimeout(700);
      const [m, now] = await evidence();
      check(p.at, doubtful ? m === n && now === ev : m === n + 1 && now !== ev, `evidence ${n} -> ${m}, in use ${ev} -> ${now}`);
      if (doubtful) check(p.at, await p.getByRole("button", { name: "새 파일로 처음부터 복제" }).isVisible(), "no way to copy anew");
      await p.context().close();
    }
  },
  async investigation(b) {
    const p = await open(b);
    await p.go("/edu/investigation");
    check(p.at, (await p.locator("main a.panel").count()) === 3, "not three investigations to choose from");
    await p.getByText("반납된 USB와 외부 통신 기록").click();
    await p.getByRole("button", { name: /사건 맡기/ }).click();
    await p.getByRole("link", { name: "사건 작업공간에서 조사" }).waitFor();
    for (const [i, a] of ["그 글자는 남아 있지 않다", "files.exfil-drop.example", "GET /upload/design.zip", "이 자료로는 알 수 없다"].entries()) {
      const q = p.getByLabel(`Q${i + 1}`, { exact: true });
      if (i === 1) await q.fill(a); else await q.getByText(a).click();
      if (i < 3) await p.locator("main").getByRole("button", { name: "ev-usb" }).nth(i).click();
    }
    await p.getByRole("button", { name: "결론 제출" }).click();
    await p.getByText("88점").waitFor();  // three with evidence, one without: 3.5 of 4
    await p.getByText("모범 보고서 보기").click();
    await p.getByText("말할 수 없는 것").waitFor();
  },
  /* A new learner clicks from 01 to the first promotion and to 04. Nothing is set from outside; the tools are open all the time. */
  async course(b) {
    const p = await open(b), main = p.locator("main");
    const step = (n) => p.locator(`[data-step="${n}"].on`), press = (name) => main.getByRole("button", { name, exact: true }).click();
    await p.go("/edu/course");
    check(p.at, (await main.locator(".btn.big").count()) === 1, "more than one thing to start with");
    await p.go("/edu/course/u03", "locked unit");
    await main.getByText("아직 열리지 않은 단원입니다").waitFor();
    for (const [h, what] of [["/edu/easy", "실수로 지운 사진"], ["/edu/practice", "사라진 파티션 찾기"], ["/pro/disk", "작업할 사건을 고르세요"], ["/edu/learn/c-fat", "FAT 파일시스템 구조"]]) {
      await p.go(h, `without progress ${h}`);
      await main.getByText(what).first().waitFor();
    }
    const through = async (u) => {
      await p.waitForFunction((x) => location.hash.endsWith(x), u);
      await step(0).waitFor();
      for (const n of [0, 1, 2, 3]) { await step(n).locator(".in-step > .stack > div > .btn, .in-step > div > .btn").last().click(); await step(n + 1).waitFor(); }
    };
    const answer = async (n, ...want) => {
      const f = p.locator("form.check").nth(n);
      for (const [k, x] of want.entries()) if (await f.locator(".nums").count()) await f.locator(".nums input").nth(k).fill(x); else await f.locator("label.opt", { hasText: x }).locator("input").check();
      await f.getByRole("button", { name: "확인하기", exact: true }).click();
    };
    await p.go("/edu/course");
    await main.getByRole("link", { name: "첫 조사 시작" }).click();
    await step(0).waitFor();
    await step(0).locator("input").first().check();
    await through("u01");
    await answer(1, "USB를 반납한 사람");
    await main.getByText("사람을 가리키는 기록이 있는지").waitFor();
    await p.waitForTimeout(700);  // what is typed is saved a moment later
    await p.reload();
    await step(4).waitFor();  // back where it was left, with the answer still chosen
    check("course: reload", await p.locator("form.check").nth(1).locator("input").first().isChecked(), "the draft is gone");
    await answer(0, "항목의 첫 바이트가", "이름의 나머지는");
    await p.locator("form.check").first().getByText("해결").waitFor();
    // the answer of B is shown: another question has to be solved
    await answer(1, "USB를 반납한 사람");
    await press("답 보기");
    await press("다른 문제로 다시 확인");
    await main.getByText("이 항목으로 사진을 지운 시각을").waitFor();
    await answer(1, "이 항목에는 시각이 하나도 없다");
    await main.getByText("시각을 적은 칸을 모두 찾아").waitFor();
    check("course: last question", (await main.getByRole("button", { name: "답 보기" }).count()) === 0, "offers its answer");
    await answer(1, "삭제 시각 칸은 없다");
    await step(5).waitFor();
    await main.getByRole("link", { name: /02 사본과/ }).click();
    await through("u02");
    await answer(0, "WEEKLY-2.TXT"); await p.locator("form.check").first().getByText("해결").waitFor();
    await answer(1, "받은 때의 내용과 같다"); await step(5).waitFor();
    await main.getByRole("link", { name: /03 저장/ }).click();
    await through("u03");
    await answer(0, "0x200", "1,127,936"); await p.locator("form.check").first().getByText("해결").waitFor();
    check("course: before the last check", (await main.getByText("일병 루페가 됐어요").count()) === 0, "promoted too early");
    await answer(1, "같은 바이트가 있다");
    await main.getByText("일병 루페가 됐어요").waitFor();
    await main.getByRole("link", { name: /04 MBR/ }).click();
    await step(0).waitFor();
    await p.go("/edu/course", "course after the promotion");
    check(p.at, (await main.innerText()).includes("일병 · 초급") && !(await main.getByText("일병 루페가 됐어요").count()), "rank or a second celebration");
    // to a tool with the training case and back; a real case has no way back to a lesson
    await p.route(/\/place$/, async (r) => { await new Promise((ok) => setTimeout(ok, 1500)); await r.continue().catch(() => {}); });  // a slow computer: the lesson is read again before its place was saved
    await p.go("/edu/course/u04");
    for (const n of [0, 1]) await step(n).locator(".btn").last().click();
    await press("훈련 사건 만들기");
    await main.getByRole("link", { name: "파티션 복구", exact: true }).first().click();
    await p.waitForFunction(() => location.hash === "#/pro/partition");
    await p.getByRole("link", { name: "04단원으로" }).click();
    await step(2).waitFor();
    await p.evaluate((c) => localStorage.setItem("dfc.case", c), S.case);
    await p.reload();
    await p.go("/pro/case", "real case");
    check(p.at, (await p.getByText("04단원으로").count()) === 0, "a real case points to a lesson");
    await p.context().close();
  },
  async "look together"(b) {
    const p = await open(b);
    await p.go("/edu/course/together");
    await p.locator("main select").selectOption("u15");
    await p.getByText("GET /upload/design.zip HTTP/1.1").waitFor();
    check(p.at, (await p.locator("main form").count()) === 0, "questions in the class view");
    await p.context().close();
  },
  /* Everything is handed in: the screen says which files are right and which are not the original. */
  async "practice results"(b) {
    const p = await open(b), main = p.locator("main");
    await p.go("/edu/practice/p-deleted-overwrite");
    await main.getByRole("button", { name: /실습 시작/ }).click();
    await main.getByRole("link", { name: "삭제 파일 복구" }).first().click();
    await main.getByRole("button", { name: "보이는 항목 모두 선택" }).click();
    await main.getByRole("button", { name: /선택한 3개 복구/ }).click();
    // TSK returns just the first cluster of two files. Neither may appear as an unqualified success.
    await main.getByText("완료 · 빠진 항목 2", { exact: true }).first().waitFor();
    const partial = main.getByText("일부만 저장", { exact: true });
    await partial.nth(1).waitFor();
    check(p.at, await partial.count() === 2, "expected two short recovery outputs");
    await partial.first().click();
    const detail = main.getByText(/partial file \(1024\/(5541|38523) bytes\)/);
    await detail.first().waitFor();
    await p.keyboard.press("Escape");
    await detail.first().waitFor({state: "hidden"});
    await p.go("/edu/practice/p-deleted-overwrite", "practice results");
    await main.getByRole("button", { name: /복구 작업 1개 제출/ }).click();
    await main.getByText("맞은 파일 (원본과 해시가 같음) 1").waitFor();
    await main.getByText("원본과 다른 파일 2").waitFor();
    await p.context().close();
  },
  async "course cannot be loaded"(b) {
    const p = await open(b);
    p.at = "course chunk missing"; p.expectError = true;
    await p.route(/assets\/Academy-/, (r) => r.abort());
    await p.evaluate(() => { location.hash = "/edu/course"; });
    await p.getByText("이 화면을 불러오지 못했습니다").waitFor();
    out.problems = out.problems.filter((x) => !x.startsWith(`${p.at}:`));  // the browser reports the missing file, as it should
    await p.go("/edu/easy", "Easy Center while the course is missing");
    await p.getByText("실수로 지운 사진").first().waitFor();
    await p.go("/pro/disk", "tools while the course is missing");
    await p.context().close();
  },
  async assessment(b) {
    const p = await open(b);
    await p.go("/edu/assessment");
    await p.locator("main input[type=radio]").first().waitFor();
    for (const name of await p.locator("main input[type=radio]").evaluateAll((l) => [...new Set(l.map((x) => x.name))])) await p.locator(`main input[name="${name}"]`).first().check();
    await p.getByRole("button", { name: "채점" }).click();
    await p.getByText("영역별 역량").waitFor();
    const links = p.getByText("약점 기반 추천").locator("xpath=../../..").locator("a");
    await links.first().waitFor().catch(() => {});  // the page asks for them only after the grading
    check(p.at, (await links.count()) > 0, "nothing recommended after wrong answers");
  },
  async learning(b) {
    const p = await open(b);
    const ids = await p.evaluate(async () => (await (await fetch("/api/edu/content?kind=concepts")).json()).map((x) => x.id));
    for (const id of ids) {
      await p.go(`/edu/learn/${id}`, id);
      const n = await p.evaluate(() => document.querySelector("main").innerText.length);
      check(id, n > 200, `only ${n} characters`);
    }
    out.facts.concepts = ids.length;
    check("learn", JSON.parse(await p.evaluate(() => localStorage.getItem("dfc.seen"))).length === ids.length, "read lessons are not remembered");
  },
  // The Windows package comes without Volatility 3: its own part says so, the rest of the memory screen stays
  async "memory without Volatility 3"(b) {
    const p = await open(b);
    await p.route(/\/api\/system$/, async (route) => {
      const r = await route.fetch(), j = await r.json();
      Object.assign(j.engines.find((e) => e.id === "volatility3"), { available: false, separate: true, install: "dfc.cmd volatility" });
      await route.fulfill({ response: r, json: j });
    });
    await p.reload();
    await p.go("/pro/memory");
    await p.getByText("프로세스 분석: 준비 안 됨").waitFor();
    await p.getByText("dfc.cmd volatility").waitFor();
    await p.go("/engines");
    await p.locator("main table .chip.warn").first().waitFor();
    const chips = await p.locator("main table .chip.warn").allInnerTexts();
    check(p.at, chips.filter((x) => x.includes("준비 안 됨")).length === 1, `not set up: ${chips}`);
    check(p.at, (await p.locator("main table .chip.ok").count()) > 5, "the other engines are not shown as available");
    if (S.win) check(p.at, /^DFC 루페 [\d.]+ \(Windows\)$/.test(await p.locator(".brand .win").getAttribute("title")), "name of the edition");
  },
  async "small window"(b) {
    const p = await open(b, { case: S.case, ev: S.disk }, { viewport: { width: 390, height: 800 } });
    for (const h of ["/", "/pro/case", "/edu/easy"]) {
      await p.go(h, `390 px ${h}`);
      const over = await p.evaluate(() => document.documentElement.scrollWidth - innerWidth);
      check(p.at, over <= 1, `${over}px wider than the window`);
    }
    await p.getByRole("button", { name: "메뉴" }).click();
    await p.getByRole("link", { name: "디스크 탐색기" }).first().click();
    await p.waitForFunction(() => location.hash === "#/pro/disk");
  },
};

(async () => {
  const browser = await engine.launch();
  const only = process.env.DFC_UI_ONLY;  // name of one flow, while working on it
  const jobs = only ? [] : [["classic", "light", "ko"], ["classic", "dark", "en"], ["ember", "light", "en"], ["ember", "dark", "ko"], ["arena", "light", "ko"], ["arena", "dark", "en"], ["dense", "light", "en"], ["dense", "dark", "ko"]].map((m) => () => sweep(browser, m));
  for (const [name, f] of Object.entries(FLOWS)) if (!only || name === only) jobs.push(() => f(browser).catch((e) => bad(name, String(e.message).split("\n").slice(0, 3).join(" "))));
  await Promise.all([0, 1, 2, 3].map(async () => { while (jobs.length) await jobs.shift()().catch((e) => bad("sweep", String(e.message).split("\n")[0])); }));
  await browser.close();
  console.log(JSON.stringify(out));
})().catch((e) => { console.error(e); process.exit(1); });
