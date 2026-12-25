// Runs frontend/src/look.ts with a stand-in for the page. Called by test_looks.py: node look_check.mjs <look.ts>
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import * as mod from "node:module";
if (!mod.stripTypeScriptTypes) process.exit(3);

const store = new Map(), links = [];
let answer = "load";  // what happens to a file: "load", "error" or nothing
globalThis.localStorage = { getItem: (k) => store.get(k) ?? null, setItem: (k, v) => store.set(k, v) };
globalThis.document = {
  documentElement: { dataset: {} },
  createElement: () => ({ dataset: {}, remove() { links.splice(links.indexOf(this), 1); } }),
  head: { append(l) { links.push(l); const now = answer; if (now) queueMicrotask(() => l[`on${now}`]?.()); } },
  querySelectorAll: () => [...links],
};
const realTimeout = setTimeout;
globalThis.setTimeout = (f, ms, ...a) => { const t = realTimeout(f, ms === 5000 ? 30 : ms, ...a); return t; };
const ts = readFileSync(process.argv[2], "utf8").replace(/^import (\w+) from "(.+)\?url";$/gm, 'const $1 = "$2";');
const { savedLook, wear, worn, layoutOf } = await import("data:text/javascript," + encodeURIComponent(mod.stripTypeScriptTypes(ts)));
const page = () => ({ ...document.documentElement.dataset });
const files = () => links.map((l) => l.dataset.look);

for (const [saved, want] of [[null, "classic"], ["classic", "classic"], ["ember", "ember"], ['"ember"', "ember"], ['"classic"', "classic"], ["arena", "arena"],
  ["dense", "dense"], ["orbit", "classic"], ["", "classic"], ["{}", "classic"], ["null", "classic"], ["<b>", "classic"]]) {
  store.clear(); if (saved !== null) store.set("dfc.design", saved);
  assert.equal(savedLook(), want, `saved: ${saved}`);
}
assert.equal(await wear("classic"), true);
assert.deepEqual([page(), files(), worn()], [{ design: "classic" }, [], "classic"]);
assert.equal(await wear("ember"), true);
assert.deepEqual([page(), files()], [{ design: "ember" }, []]);
assert.equal(await wear("dense"), true);
assert.deepEqual([page(), files(), worn()], [{ design: "classic", skin: "dense" }, ["dense"], "dense"]);
assert.equal(await wear("arena"), true);
assert.deepEqual([page(), files()], [{ design: "ember", skin: "arena" }, ["arena"]]);
assert.equal(await wear("arena"), true);
assert.deepEqual(files(), ["arena"], "the same look again loads nothing");
for (answer of ["error", ""]) {  // missing, or no answer at all
  assert.equal(await wear("dense"), false);
  assert.deepEqual([page(), files()], [{ design: "ember", skin: "arena" }, ["arena"]], "stays as it was");
}
answer = "load";
const [first, second] = await Promise.all([wear("dense"), wear("classic")]);
assert.deepEqual([first, second, page(), files()], [null, true, { design: "classic" }, []], "the later pick counts");
const twice = await Promise.all([wear("dense"), wear("dense")]);
assert.deepEqual([twice, page(), files()], [[null, true], { design: "classic", skin: "dense" }, ["dense"]]);
assert.deepEqual([layoutOf("arena"), layoutOf("dense"), layoutOf("ember")], ["ember", "classic", "ember"]);
