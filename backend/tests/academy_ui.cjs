// A first visit, then a review with every step open. Input positions come from test_ui.py.
const assert = require("node:assert/strict");
const engine = require("playwright")[process.env.DFC_TEST_BROWSER || "chromium"];
const [start, lang] = process.argv.slice(2);
const units = JSON.parse(require("node:fs").readFileSync(0, "utf8"));
const ko = lang === "ko";
const desktop = { width: 1440, height: 900 };

async function review(page, id) {
  await page.reload(); // no one-time promotion panel
  await page.locator(".onward").waitFor();
  await page.getByRole("button", { name: ko ? "모두 펼치기" : "Open all" }).click();
  await page.locator(".step.on[data-step='4']").waitFor();
  if (id === "u17" || id === "u18") await page.locator(".report-form textarea").nth(6).waitFor();
  const sizes = await page.locator("main").evaluate(async (main) => {
    await document.fonts.ready;
    return {
      height: main.scrollHeight, visible: main.clientHeight, overflow: main.scrollWidth - main.clientWidth,
      fields: [...main.querySelectorAll(".report-form textarea")].map(t => [t.offsetWidth, t.offsetHeight]),
    };
  });
  console.log(lang, id, sizes.height, sizes.visible);
  assert.equal(await page.locator(".step.on").count(), 6);
  assert.equal(sizes.overflow, 0);
  assert.ok(sizes.height <= 3.5 * sizes.visible, JSON.stringify(sizes));
  if (id === "u17" || id === "u18") {
    assert.equal(sizes.fields.length, 7);
    sizes.fields.forEach(([w, h], i) => assert.ok(w >= 418 && h >= [38, 38, 79, 59, 59, 59, 38][i]));
  }
  await page.setViewportSize({ width: 390, height: 800 });
  assert.equal(await page.locator("main").evaluate(m => m.scrollWidth - m.clientWidth), 0);
  await page.setViewportSize(desktop);
}

// Optional hands-on run in addition to the ordinary example-only completion path.
async function practice(page, uid, tools) {
  const create = tools.getByRole("button", { name: ko ? "훈련 사건 만들기" : "Make a training case" });
  if (!await create.count()) return;
  await create.click();
  const link = tools.locator('a[href^="#/pro/"]').first();
  await link.waitFor({ timeout: 60000 });
  const api = async (route, data) => {
    const r = await page.request.fetch(new URL("/api/" + route, page.url()).href, {
      method: data ? "POST" : "GET", data, failOnStatusCode: true
    });
    try { return await r.json(); } finally { await r.dispose(); }
  };
  const u = await api("academy/units/" + uid);
  const { case_id, evidence_id } = u.case;
  const training = await api("cases/" + case_id);
  assert.equal(training.kind, "training");
  await link.click();
  const back = page.locator('a.chip[href="#/edu/course/' + uid + '"]').first();
  await back.waitFor();
  await page.locator("main h1, main h2").first().waitFor();
  const done = async id => {
    for (let n = 0; n < 600; n++) {
      const job = await api("jobs/" + id);
      if (!["running", "queued"].includes(job.status)) {
        assert.equal(job.status, "done", uid + " " + job.message);
        return job.result;
      }
      await page.waitForTimeout(150);
    }
    throw Error(uid + " timeout");
  };
  for (const job of training.jobs) await done(job.id);
  if (u.practice) {
    const kind = u.practice.job;
    const params = { evidence_id };
    if (kind === "recover_deleted") params.offset = 1048576;
    const id = (await api("jobs", {kind, case_id, params})).id;
    const result = await done(id);
    if (kind === "hash_evidence") assert.equal(result.verify, true);
    if (kind === "recover_deleted" || kind === "carve") assert(result.files.length);
    assert.equal((await api("academy/units/" + uid)).practice.done, true);
  }
  await back.click();
  await page.locator('[data-step="2"].on').waitFor();
  console.log(lang, uid, "training", u.practice?.job || "view");
}

// A writer delays pagehide saves while WAL readers can still see the preceding draft.
// The Python harness supplies this browser's throw-away database only.
async function holdWriter() {
  const [, , , , python, db] = process.argv;
  const child = require("node:child_process").spawn(python, ["-c", [
    "import sqlite3,sys,time",
    "with sqlite3.connect(sys.argv[1]) as c:",
    "    c.execute('BEGIN IMMEDIATE')",
    "    print('ready', flush=True)",
    "    time.sleep(1.5)",
  ].join("\n"), db], { stdio: ["ignore", "pipe", "inherit"], windowsHide: true });
  await new Promise((resolve, reject) => {
    child.once("error", reject);
    child.once("exit", () => reject(new Error("No SQLite write lock")));
    child.stdout.once("data", resolve);
  });
}

async function walk(browser) {
  const page = await browser.newPage({ viewport: desktop, locale: lang, reducedMotion: "reduce" });
  page.setDefaultTimeout(10000);
  const errors = [];
  page.on("pageerror", e => errors.push(e.message));
  page.on("response", r => { if (r.status() >= 400) errors.push(r.url()); });
  await page.addInitScript(lang => {
    localStorage.setItem("dfc.lang", lang);
    localStorage.setItem("dfc.theme", lang === "ko" ? "dark" : "light");
  }, lang);
  await page.goto(start);
  const step = n => page.locator(`[data-step="${n}"].on`);
  const report = page.locator(".report-form");
  const observation = ko ? "USB 항목의 첫 바이트가 E5" : "First byte of USB entry is E5";
  const sentence = ko ? "사람은 알 수 없다" : "The person is unknown";
  await page.locator('a[href="#/edu/course"]').first().click();
  await page.locator("main .btn.big").click();
  for (const [uid, checks] of Object.entries(units)) {
    await step(0).waitFor();
    assert.ok(page.url().endsWith("/" + uid), page.url());
    await step(0).locator("input").first().check();
    if (uid === "u01") await step(0).locator("input:checked:disabled").waitFor();
    for (let n = 0; n < 4; n++) {
      if (n === 2 && process.env.DFC_TEST_PRACTICE === "1") await practice(page, uid, step(n));
      await step(n).locator(".in-step .btn").last().click();
      await step(n + 1).waitFor();
    }
    for (const [i, answers] of checks.entries()) {
      const form = page.locator("form.check").nth(i);
      const submit = () => form.getByRole("button", { name: ko ? "확인하기" : "Check", exact: true }).click();
      if (uid === "u12" && i === 1) {
        await form.locator("input").first().check();
        await submit();
        await form.locator("[aria-live] p").last().waitFor();
        await submit();
        await form.getByRole("button", { name: ko ? "그 자리 보기" : "Show me the place" }).click();
        await step(1).locator('details.marked[open][data-block="run"]').waitFor();
        await page.locator('[data-step="4"] h2 button').click();
        assert.ok(await form.locator("input").first().isChecked());
      }
      const pairs = form.locator("fieldset");
      const paired = await pairs.count();
      for (const [j, answer] of answers.entries()) {
        if (typeof answer === "string") await form.locator(".nums input").nth(j).fill(answer);
        else await (paired ? pairs.nth(j) : form).locator("input").nth(answer).check();
      }
      await submit();
      if (i < checks.length - 1 || uid === "u18") await form.locator(".chip.ok").waitFor();
    }
    if (uid === "u18") {
      assert.equal(await report.locator("textarea").nth(2).inputValue(), observation);
      await report.locator("button").click();
      await report.locator("textarea[aria-invalid=true]").waitFor();
      for (const i of [0, 5]) await report.locator("input").nth(i).check();
      await report.locator("textarea").nth(5).fill(sentence);
      await report.locator("button").click();
    }
    await step(5).locator(".onward").waitFor();
    if (["u03", "u08", "u15", "u18"].includes(uid)) await page.locator(".promo").waitFor();
    if (uid === "u17") {
      if (ko && process.argv[5]) await holdWriter();
      await report.locator("textarea").nth(2).fill(observation);
      await step(5).locator("textarea").last().fill(sentence);
      await page.reload(); // inside the debounce interval
      assert.equal(await report.locator("textarea").nth(2).inputValue(), observation);
      assert.equal(await step(5).locator("textarea").last().inputValue(), sentence);
    }
    if (["u04", "u08", "u17", "u18"].includes(uid)) await review(page, uid);
    await page.locator(".onward a.btn").click();
  }
  await page.locator(".paper").getByText(observation, { exact: true }).waitFor();
  await page.reload();
  await page.locator(".paper").getByText(observation, { exact: true }).waitFor();
  assert.deepEqual(errors, []);
}

(async () => {
  const browser = await engine.launch();
  try { await walk(browser); } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode = 1; });
