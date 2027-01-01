// Simulated CSS viewport sizes only. No OS scaling settings or desktop capture.
const assert = require("node:assert/strict");

module.exports = async function layout(browser, url, cid, eid) {
  const sizes = [[390, 800, 1]];
  for (const [w,h] of [[1280,720],[1366,768],[1920,1080]])
    for (const scale of [1,1.25,1.5,1.75,2,2.5]) sizes.push([Math.floor(w/scale),Math.floor(h/scale),scale]);
  const problems = [];
  for (const lang of ["ko", "en"]) {
    const ctx = await browser.newContext({locale:lang, reducedMotion:"reduce"});
    const page = await ctx.newPage();
    page.on("pageerror", e => problems.push(e.message));
    await page.addInitScript(({lang,cid,eid}) => {
      for (const [k,v] of Object.entries({lang,case:cid,ev:eid,theme:lang === "ko" ? "dark" : "light"}))
        localStorage.setItem("dfc." + k,v);
    },{lang,cid,eid});
    await page.goto(url);
    for (const route of ["/pro/disk", "/pro/deleted", "/edu/course/u01"]) {
      await page.evaluate(h => location.hash = h,route);
      const table = route.startsWith("/pro/");
      const target = page.locator(table ? (route === "/pro/disk" ? ".file-sort" : "main .vrow input") : ".step.on").first();
      await target.waitFor();
      if (table) await page.locator("main .vrow").first().waitFor();
      for (const [width,height,scale] of sizes) {
        await page.setViewportSize({width,height});
        const result = await page.evaluate(async route => {
          await document.fonts.ready;
          await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
          const main = document.querySelector("main");
          const vt = main.querySelector(".vt");
          const row = vt?.querySelector(".vrow");
          return {
            over:Math.max(main.scrollWidth-main.clientWidth, document.documentElement.scrollWidth-innerWidth),
            height:vt?.clientHeight, path:row?.children[route === "/pro/deleted" ? 2 : 0]?.clientWidth,
            rendered:vt?.querySelectorAll(".vrow").length,
          };
        }, route);
        if (result.over > 1 || (table && (!result.height || !result.rendered || result.rendered > 80 || result.path < 36)))
          problems.push({lang,route,width,height,scale,result});
      }
    }
    await ctx.close();
  }
  console.log(JSON.stringify({layouts:6*sizes.length, problems}));
  assert.equal(problems.length,0);
};
