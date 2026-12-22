import { useEffect, useMemo, useState } from "react";
import { Cat } from "../brand/Cat";
import { Icon } from "../brand/Icons";
import { api, Md, useApi, useSt, useT } from "../lib";
import { Grade, Lens, Page, Panel } from "../ui";
import { Related } from "./Edu";

export default function VisualPage({ id }: { id?: string }) {
  const { t, tt } = useT();
  const { data: list } = useApi<any[]>("/api/edu/content?kind=visuals");
  const { data: item } = useApi<any>(id ? `/api/edu/item/${id}` : null, [id]);
  const ICON: Record<string, string> = { fat: "disk", hash: "evidence", ddrescue: "imaging" };
  if (!id || !item) return (
    <Page id="visual">
      <div className="say" style={{ marginBottom: 16 }}><Cat mood="think" /><div className="bubble">{t("여기는 시뮬레이션입니다. 규칙은 실제 엔진과 같지만, 화면 속 디스크는 진짜가 아닙니다. 마음껏 망가뜨려 보고, FAT 실험실에서는 그 상태를 진짜 디스크 이미지로 내보내 실제 엔진으로 확인해 보세요.",
        "This is a simulation: same rules as the real engines, but the disk on screen is not real. Break things freely; in the FAT lab you can export the state as a real disk image and check it with the real engine.")}</div></div>
      <div className="grid3">{(list ?? []).map((v) => <a key={v.id} className="panel pad" href={`#/edu/visual/${v.id}`} style={{ textDecoration: "none", color: "inherit", display: "grid", gap: 8, boxShadow: "inset 3px 0 0 var(--sim)" }}>
        <div className="row"><Icon name={ICON[v.sim] ?? "visual"} size={22} /><span className="chip sim">{t("시뮬레이션", "simulation")}</span></div>
        <b style={{ fontSize: 15 }}>{tt(v.title)}</b><span className="muted small">{tt(v.summary)}</span></a>)}</div>
    </Page>
  );
  return (
    <Page id="visual" title={tt(item.title)} desc={tt(item.summary)} actions={<a className="btn ghost" href="#/edu/visual"><Icon name="back" />Visual Lab</a>}>
      {item.simplifications && <p className="small muted" style={{ marginTop: -6 }}><span className="chip sim">{t("단순화한 부분", "Simplified")}</span> {item.simplifications.map(tt).join(" · ")}</p>}
      <div className="stack" style={{ marginTop: 14 }}>
        {item.sim === "fat" && <FatSim />}
        {item.sim === "hash" && <HashSim />}
        {item.sim === "ddrescue" && <RescueSim />}
        <Related items={item.related} />
      </div>
    </Page>
  );
}

const SimFrame = ({ children }: { children: React.ReactNode }) => {
  const { t } = useT();
  return <div className="simframe"><span className="chip sim simtag">{t("시뮬레이션 · 실제 디스크 아님", "Simulation · not a real disk")}</span>{children}</div>;
};

/* ---------- FAT simulation: same allocation rules as the Lab Image Factory (lowest free first) ---------- */
type File = { id: number; name: string; clusters: number[]; size: number; deleted: boolean; color: string };
type S = { fat: number[]; owner: (number | null)[]; content: (number | null)[]; files: File[]; trim: boolean; log: [string, string]; nextId: number;
  ops: any[] };  // what the Lab Image Factory must replay to reach exactly this state (rewinding rewinds it too)
const N = 32, EOC = 0xffff;
const COLORS = ["#4C78B5", "#35D0BA", "#F2B233", "#C3A9FF", "#8FB41F", "#FF8A8A", "#8DB4FF", "#E07B2E"];
const init: S = { fat: Array(N).fill(0), owner: Array(N).fill(null), content: Array(N).fill(null), files: [], trim: false, log: ["빈 볼륨 (클러스터 2–33)", "Empty volume (clusters 2–33)"], nextId: 1, ops: [] };

function alloc(s: S, n: number, gap: number) {
  const got: number[] = []; let skip = 0;
  for (let c = 0; c < N && got.length < n; c++) {
    if (s.fat[c] !== 0) continue;
    if (skip) { skip--; continue; }
    got.push(c);
    if (gap && got.length % Math.max(1, Math.floor(n / 2)) === 0) skip = gap;
  }
  return got.length === n ? got : null;
}

function recoverability(s: S, f: File): { grade: string; why: [string, string] } {
  // FAT undelete: start cluster + size, contiguity assumed (chain is gone)
  const assumed = Array.from({ length: f.clusters.length }, (_, i) => f.clusters[0] + i);
  const intact = assumed.filter((c, i) => c < N && s.content[c] === f.id && f.clusters[i] === c).length;
  const realloc = assumed.filter((c) => c < N && s.owner[c] !== null).length;
  if (realloc === assumed.length) return { grade: "C", why: ["모든 클러스터가 다른 파일에 재할당됨", "All clusters reallocated to other files"] };
  if (intact === assumed.length) return { grade: "A", why: ["모든 클러스터가 비어 있고 원래 내용 그대로", "All clusters free with original content"] };
  if (realloc) return { grade: "B", why: [`${realloc}/${assumed.length} 클러스터 재할당(덮어쓰기)`, `${realloc}/${assumed.length} clusters reallocated`] };
  return { grade: "B", why: s.trim ? ["TRIM으로 해제 블록이 0이 됨", "TRIM zeroed the freed blocks"] : ["조각난 파일: 연속 가정으로 읽으면 다른 데이터가 섞임", "Fragmented: reading contiguously mixes in other data"] };
}

function FatSim() {
  const { t } = useT();
  const st = useSt();
  const [hist, setHist] = useState<S[]>([init]);
  const [at, setAt] = useState(0);
  const [sel, setSel] = useState<number | null>(null);
  const [name, setName] = useState("PHOTO.JPG");
  const [size, setSize] = useState(4);
  const [frag, setFrag] = useState(false);
  const [exportMsg, setExportMsg] = useState<any>(null);
  const [warn, setWarn] = useState("");
  const [busy, setBusy] = useState(false);
  const s = hist[at];
  const prev = hist[at - 1];
  const go = (i: number) => { setAt(i); setExportMsg(null); setWarn(""); };  // the export note belongs to the state it was made from
  const push = (n: Omit<S, "ops">, op?: any) => { setHist([...hist.slice(0, at + 1), { ...n, ops: op ? [...s.ops, op] : s.ops }]); go(at + 1); };
  const create = () => {
    const nm = name.toUpperCase();
    if (!/^[A-Z0-9_~-]{1,8}(\.[A-Z0-9]{1,3})?$/.test(nm)) return setWarn(t("8.3 형식 이름을 쓰세요 (예: PHOTO.JPG)", "Use an 8.3 name (e.g. PHOTO.JPG)"));
    if (s.files.some((f) => !f.deleted && f.name === nm)) return setWarn(t("같은 이름의 파일이 이미 있습니다", "A file with that name exists"));
    const c = alloc(s, size, frag ? 3 : 0);
    if (!c) return setWarn(t("빈 공간이 부족합니다", "Volume full"));
    const fat = [...s.fat], owner = [...s.owner], content = [...s.content];
    c.forEach((x, i) => { fat[x] = c[i + 1] ?? EOC; owner[x] = s.nextId; content[x] = s.nextId; });
    const f: File = { id: s.nextId, name: nm, clusters: c, size, deleted: false, color: COLORS[s.nextId % COLORS.length] };
    const overw = s.files.filter((o) => o.deleted && o.clusters.some((x) => c.includes(x) && s.content[x] === o.id)).map((o) => o.name);
    const where = c.map((x) => x + 2).join(",");
    push({ ...s, fat, owner, content, files: [...s.files, f], nextId: s.nextId + 1,
      log: [`${nm} 생성: 가장 앞의 빈 클러스터부터 ${where}` + (overw.length ? ` — 삭제된 ${overw.join(", ")}의 데이터를 덮어씀!` : ""),
        `Created ${nm}: lowest free clusters first, ${where}` + (overw.length ? ` — overwrote deleted ${overw.join(", ")}!` : "")] },
      { op: "add", path: nm, gen: "bin", size: size * 1024 - 100, ...(frag ? { fragment_gap: 3 } : {}) });
  };
  const del = (id: number) => {
    const f = s.files.find((x) => x.id === id)!;
    const fat = [...s.fat], owner = [...s.owner], content = [...s.content];
    f.clusters.forEach((x) => { fat[x] = 0; owner[x] = null; if (s.trim) content[x] = null; });
    push({ ...s, fat, owner, content, files: s.files.map((x) => (x.id === id ? { ...x, deleted: true } : x)),
      log: [`${f.name} 삭제: 디렉터리 엔트리 첫 바이트 → 0xE5, FAT 체인 → 0` + (s.trim ? ", TRIM으로 데이터 블록도 0" : ", 데이터는 그대로"),
        `Deleted ${f.name}: first dirent byte → 0xE5, FAT chain → 0` + (s.trim ? ", TRIM zeroed the data" : ", data untouched")] }, { op: "delete", path: f.name, ...(s.trim ? { trim: true } : {}) });
  };
  const fileOf = (id: number | null) => s.files.find((f) => f.id === id);
  const selFile = s.files.find((f) => f.id === sel);
  const dirent = (f: File) => {
    const nm = f.name.split(".");
    const raw = (nm[0].padEnd(8) + (nm[1] ?? "").padEnd(3)).split("").map((ch) => ch.charCodeAt(0));
    if (f.deleted) raw[0] = 0xe5;
    const start = f.clusters[0] + 2, bytes = f.size * 1024 - 100;
    return [...raw, 0x20, ...Array(14).fill(0), start & 255, start >> 8, bytes & 255, (bytes >> 8) & 255, (bytes >> 16) & 255, 0];
  };
  const prevDirent = (f: File) => { const p = prev?.files.find((x) => x.id === f.id); return p ? dirent(p) : null; };
  const grades = s.files.filter((f) => f.deleted).map((f) => recoverability(s, f).grade);
  const CH: [string, [string, string], boolean][] = [
    ["A", ["삭제했지만 완전히 되살릴 수 있는 파일(A) 만들기", "Make a deleted file that is fully recoverable (A)"], grades.includes("A")],
    ["C", ["새 파일로 삭제 파일을 완전히 덮어쓰기(C)", "Fully overwrite a deleted file with a new one (C)"], grades.includes("C")],
    ["B", ["덮어쓰지 않았는데도 부분 복구(B)가 되는 파일 만들기", "Get a partial recovery (B) without overwriting"], s.files.some((f) => f.deleted && recoverability(s, f).grade === "B" && !f.clusters.some((c) => s.owner[c] !== null))],
  ];
  return (
    <SimFrame>
      <div className="grid2" style={{ gridTemplateColumns: "minmax(0, 1fr) 320px", marginTop: 6 }}>
        <div className="stack">
          <div className="row">
            <input className="in mono" style={{ width: 130 }} value={name} onChange={(e) => setName(e.target.value)} aria-label={t("파일 이름", "file name")} />
            <label className="row small">{t("크기", "Size")} <input className="in" type="number" min={1} max={12} value={size} onChange={(e) => setSize(Math.max(1, Math.min(12, Math.round(+e.target.value) || 1)))} style={{ width: 64 }} /> {t("클러스터", "clusters")}</label>
            <label className="row small"><input type="checkbox" checked={frag} onChange={(e) => setFrag(e.target.checked)} />{t("조각나게 저장", "fragmented")}</label>
            <button className="btn" onClick={create}><Icon name="plus" />{t("파일 만들기", "Create file")}</button>
            <button className="btn danger" disabled={!selFile || selFile.deleted} onClick={() => sel && del(sel)}><Icon name="undelete" />{t("선택 파일 삭제", "Delete selected")}</button>
            <label className="row small" title="SSD TRIM"><input type="checkbox" checked={s.trim} onChange={(e) => push({ ...s, trim: e.target.checked, log: e.target.checked ? ["SSD TRIM 켜짐: 삭제 시 데이터 블록이 0으로 읽힘", "SSD TRIM on: deleted blocks read as zero"] : ["TRIM 꺼짐 (HDD 동작)", "TRIM off (HDD behaviour)"] })} />SSD TRIM</label>
          </div>
          {warn && <p className="err" style={{ margin: 0 }}>{warn}</p>}
          <div className="row">
            <button className="btn ghost small" disabled={at === 0} onClick={() => go(at - 1)}><Icon name="back" />{t("되감기", "Rewind")}</button>
            <input type="range" min={0} max={hist.length - 1} value={at} onChange={(e) => go(+e.target.value)} aria-label={t("단계", "step")} style={{ flex: 1 }} />
            <button className="btn ghost small" disabled={at === hist.length - 1} onClick={() => go(at + 1)}>{t("앞으로", "Forward")}<Icon name="chev" /></button>
            <span className="mono small">{t("단계", "step")} {at}/{hist.length - 1}</span>
          </div>
          <div className="learn" style={{ margin: 0 }}><Icon name="info" /><span>{t(...s.log)}</span></div>
          <Lens title={t("클러스터 맵", "Cluster map")} sub={t("채움 = 할당됨 · 빗금 = 삭제됐지만 데이터 남음 · 노란 테두리 = 이번 단계에서 바뀜", "solid = allocated · hatched = deleted, data remains · amber = changed this step")}>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(16, minmax(0, 1fr))", gap: 4 }}>
              {s.content.map((cid, c) => {
                const f = fileOf(cid), live = s.owner[c] !== null, changed = prev && (prev.content[c] !== cid || prev.owner[c] !== s.owner[c]);
                const bg = !f ? "#1A2633" : live ? f.color : `repeating-linear-gradient(45deg, ${f.color} 0 3px, #0E151D 3px 7px)`;
                return <button key={c} onClick={() => f && setSel(f.id)} title={`cluster ${c + 2}${f ? ` · ${f.name}${live ? "" : t(" (삭제됨, 데이터 잔존)", " (deleted, data remains)")}` : t(" · 빈 공간", " · free")}`}
                  style={{ aspectRatio: "1", background: bg, color: f && live ? "#0E151D" : "#93A1B1", border: 0, borderRadius: 4, fontSize: 10.5, fontFamily: "var(--font-mono)", cursor: f ? "pointer" : "default",
                    outline: changed ? "2px solid #F2B233" : sel && f?.id === sel ? "2px solid #fff" : "none", outlineOffset: 1 }}>{c + 2}</button>;
              })}
            </div>
            <h4 style={{ margin: "14px 0 6px", fontSize: 12.5, color: "#fff" }}>FAT</h4>
            <div className="hexv" style={{ display: "flex", flexWrap: "wrap", gap: "2px 8px" }}>{s.fat.map((v, c) => <span key={c} className={`b ${prev && prev.fat[c] !== v ? "chg" : v ? "f" : "z"}`} style={{ width: "auto", padding: "0 3px" }} title={`FAT[${c + 2}]`}>{v === EOC ? "FFFF" : v ? (v + 2).toString(16).padStart(4, "0") : "0000"}</span>)}</div>
          </Lens>
        </div>
        <div className="stack">
          <Panel title={t("도전 과제", "Challenges")} icon="flag">
            {CH.map(([g, l, ok]) => <div key={g} className="row small" style={{ padding: "5px 0", alignItems: "flex-start" }}>
              <span className={`chip ${ok ? "ok" : "outline"}`} style={{ minWidth: 26, justifyContent: "center" }}>{ok ? <Icon name="check" /> : g}</span><span style={{ flex: 1 }}>{t(...l)}</span></div>)}
            {CH.every((c) => c[2]) && <div className="say" style={{ marginTop: 8 }}><Cat mood="found" /><div className="bubble small">{t("세 등급의 원인을 모두 직접 만들었어요. 이제 이 상태를 실제 이미지로 내보내 엔진의 판정과 비교해 보세요.", "You produced all three causes yourself. Export this state as a real image and compare the engine's verdict.")}</div></div>}
          </Panel>
          <Panel title={t("디렉터리 엔트리", "Directory entries")} icon="folder" flush>
            <table className="tbl"><tbody>{s.files.map((f) => {
              const r = f.deleted ? recoverability(s, f) : null;
              return <tr key={f.id} className={`click ${sel === f.id ? "sel" : ""}`} onClick={() => setSel(f.id)}>
                <td><i style={{ display: "inline-block", width: 10, height: 10, borderRadius: 2, background: f.color }} /></td>
                <td className="mono">{f.deleted ? "σ" + f.name.slice(1) : f.name}</td><td className="small">{f.clusters.length}c @{f.clusters[0] + 2}</td>
                <td>{r ? <span className="row" style={{ gap: 6 }}><Grade g={r.grade} /><span className="small">{t(...r.why)}</span></span> : <span className="muted small">{t("사용 중", "in use")}</span>}</td></tr>;
            })}</tbody></table>
            {!s.files.length && <p className="muted small" style={{ padding: 12, margin: 0 }}>{t("파일을 만들어 보세요.", "Create a file to begin.")}</p>}
          </Panel>
          {selFile && <Lens title={t("디렉터리 엔트리 32바이트", "32-byte directory entry")} sub={t("0x00 이름(E5 = 삭제) · 0x1A 시작 클러스터 · 0x1C 크기", "0x00 name (E5 = deleted) · 0x1A first cluster · 0x1C size")}>
            <div className="hexv">{(() => { const d = dirent(selFile), p = prevDirent(selFile); return [0, 16].map((r) => <div className="r" key={r}><span className="o">{r.toString(16).padStart(2, "0")}</span>
              {d.slice(r, r + 16).map((b, i) => <span key={i} className={`b ${i === 7 ? "g" : ""} ${p && p[r + i] !== b ? "chg" : b === 0 ? "z" : ""}`}>{b.toString(16).padStart(2, "0")}</span>)}</div>); })()}</div>
          </Lens>}
        </div>
      </div>
      <Panel style={{ marginTop: 14 }}>
        <div className="row">
          <button className="btn" disabled={!s.ops.length || busy} onClick={async () => {
            setBusy(true); setWarn("");
            try {
              const r = await api("/api/labs/custom", { body: { ops: s.ops } });
              st.setCaseId(r.case_id); st.setEvId(r.evidence_id); st.refresh();
              setExportMsg(r);
            } catch (e: any) { setWarn(e.message); } finally { setBusy(false); }
          }}><Icon name="disk" />{t("이 상태를 실제 FAT16 이미지로 내보내기", "Export this state as a real FAT16 image")}</button>
          <span className="muted small">{t("시뮬레이션과 같은 할당 규칙으로 진짜 디스크 이미지를 만들어 실습 사건에 넣습니다.", "Builds a real disk image with the same allocation rules and adds it to a training case.")}</span>
        </div>
        {exportMsg && <div className="say" style={{ marginTop: 10 }}><Cat mood="found" /><div className="bubble">
          {t(`실제 이미지로 만들었습니다 (사건 #${exportMsg.case_id}). 이제 시뮬레이션이 아니라 실제 엔진이 판정합니다 — 등급이 같은지 비교해 보세요.`, `Built a real image (case #${exportMsg.case_id}). Now the real engine judges, not the simulation — compare the grades.`)}{" "}
          <a href="#/pro/deleted">{t("삭제 파일 복구 열기", "Open Deleted Recovery")}</a></div></div>}
      </Panel>
    </SimFrame>
  );
}

/* ---------- Hash avalanche: real SHA-256 via WebCrypto ---------- */
function HashSim() {
  const { t } = useT();
  const [text, setText] = useState("증거 파일 evidence.dd");
  const [bit, setBit] = useState(0);
  const [h, setH] = useState<[string, string]>(["", ""]);
  const bytes = useMemo(() => new TextEncoder().encode(text), [text]);
  const flipped = useMemo(() => { const b = new Uint8Array(bytes); if (b.length) b[Math.floor(bit / 8) % b.length] ^= 1 << (bit % 8); return b; }, [bytes, bit]);
  useEffect(() => {
    const hex = async (b: Uint8Array) => [...new Uint8Array(await crypto.subtle.digest("SHA-256", new Uint8Array(b)))].map((x) => x.toString(16).padStart(2, "0")).join("");
    Promise.all([hex(bytes), hex(flipped)]).then((r) => setH(r as any));
  }, [bytes, flipped]);
  const diffBits = h[0] && h[1] ? [...h[0]].reduce((n, c, i) => n + [...(parseInt(c, 16) ^ parseInt(h[1][i], 16)).toString(2)].filter((x) => x === "1").length, 0) : 0;
  return (
    <SimFrame>
      <div className="stack" style={{ marginTop: 6 }}>
        <label className="stack" style={{ gap: 4 }}><b>{t("원본 데이터", "Original data")}</b><input className="in" value={text} onChange={(e) => setText(e.target.value)} /></label>
        <label className="stack" style={{ gap: 4 }}><span>{t("뒤집을 비트", "Bit to flip")}: <b>{bit}</b> <span className="muted">({t("바이트", "byte")} {Math.floor(bit / 8)}, bit {bit % 8})</span></span>
          <input type="range" min={0} max={Math.max(0, bytes.length * 8 - 1)} value={bit} onChange={(e) => setBit(+e.target.value)} /></label>
        <Lens title={t("바뀐 입력 바이트", "Changed input bytes")}><div className="hexv" style={{ display: "flex", flexWrap: "wrap" }}>{[...flipped].map((b, i) => <span key={i} className={`b ${b !== bytes[i] ? "chg" : ""}`}>{b.toString(16).padStart(2, "0")}</span>)}</div></Lens>
        <Lens title="SHA-256" sub={t("실제 WebCrypto 계산", "real WebCrypto digest")}>
          <p className="mono small" style={{ wordBreak: "break-all", margin: 0 }}><span style={{ color: "var(--lens-text-2)" }}>{t("원본", "orig")} </span>{h[0]}</p>
          <p className="mono small" style={{ wordBreak: "break-all", margin: "6px 0 0" }}><span style={{ color: "var(--lens-text-2)" }}>{t("변경", "flip")} </span>{[...h[1]].map((c, i) => <span key={i} style={{ color: c !== h[0][i] ? "#FF8A8A" : undefined }}>{c}</span>)}</p>
          <div className="meter" style={{ marginTop: 10, height: 10 }}><i style={{ width: `${(diffBits / 256) * 100}%`, background: "#F2B233" }} /></div>
        </Lens>
        <div className="learn" style={{ margin: 0 }}><Icon name="bulb" /><span>{t(`입력 1비트 변경 → 출력 256비트 중 ${diffBits}비트(${Math.round(diffBits / 2.56)}%)가 바뀜. 약 50%가 이상적인 눈사태 효과입니다. 그래서 해시가 같으면 '한 비트도 바뀌지 않았다'고 말할 수 있습니다.`,
          `1 input bit → ${diffBits} of 256 output bits changed (${Math.round(diffBits / 2.56)}%). About 50% is the ideal avalanche. That is why equal hashes mean "not a single bit changed".`)}</span></div>
      </div>
    </SimFrame>
  );
}

/* ---------- ddrescue strategy: phase 1 big blocks skip errors, phase 2 per-sector retry ---------- */
function RescueSim() {
  const { t } = useT();
  const SECT = 192, BLK = 16;
  const [seed, setSeed] = useState(3);
  const bad = useMemo(() => { let x = seed * 9301 + 49297; const s = new Set<number>(); for (let i = 0; i < 4; i++) { x = (x * 9301 + 49297) % 233280; const st = Math.floor((x / 233280) * (SECT - 6)); for (let k = 0; k < 1 + (x % 4); k++) s.add(st + k); } return s; }, [seed]);
  const steps = useMemo(() => {
    const st: string[][] = []; let m = Array(SECT).fill("?");
    for (let b = 0; b < SECT; b += BLK) { const blk = Array.from({ length: BLK }, (_, i) => b + i); const err = blk.some((i) => bad.has(i)); m = [...m]; blk.forEach((i) => (m[i] = err ? "-" : "+")); st.push(m); }
    for (let i = 0; i < SECT; i++) if (m[i] === "-") { m = [...m]; m[i] = bad.has(i) ? "B" : "+"; st.push(m); }
    return st;
  }, [bad]);
  const [k, setK] = useState(0);
  const [play, setPlay] = useState(false);
  const [speed, setSpeed] = useState(150);
  useEffect(() => { if (!play) return; const id = setInterval(() => setK((x) => (x < steps.length - 1 ? x + 1 : (setPlay(false), x))), speed); return () => clearInterval(id); }, [play, speed, steps]);
  const m = steps[k] ?? [];
  const phase = k < SECT / BLK ? 1 : 2;
  const col: Record<string, string> = { "?": "#1A2633", "+": "#1F9D55", "-": "#E07B2E", B: "#D64545" };
  return (
    <SimFrame>
      <div className="stack" style={{ marginTop: 6 }}>
        <div className="row">
          <button className="btn" onClick={() => { if (k >= steps.length - 1) setK(0); setPlay(!play); }}><Icon name={play ? "pause" : "play"} />{play ? t("일시정지", "Pause") : t("재생", "Play")}</button>
          <button className="btn ghost small" onClick={() => setK(Math.max(0, k - 1))} aria-label="back"><Icon name="back" /></button>
          <input type="range" min={0} max={steps.length - 1} value={k} onChange={(e) => setK(+e.target.value)} style={{ flex: 1 }} aria-label={t("단계", "step")} />
          <button className="btn ghost small" onClick={() => setK(Math.min(steps.length - 1, k + 1))} aria-label="forward"><Icon name="chev" /></button>
          <select className="in" value={speed} onChange={(e) => setSpeed(+e.target.value)} aria-label={t("속도", "speed")}><option value={400}>0.5×</option><option value={150}>1×</option><option value={40}>4×</option></select>
          <button className="btn ghost small" onClick={() => { setSeed(seed + 1); setK(0); }}><Icon name="refresh" />{t("다른 디스크", "Another disk")}</button>
        </div>
        <div className="learn" style={{ margin: 0 }}><Icon name="info" /><span>{phase === 1 ? t(`1단계: ${BLK}섹터 블록 단위로 빠르게 읽고, 오류가 나면 블록 전체를 '재시도 대상(주황)'으로 표시하고 건너뜁니다.`, `Phase 1: read ${BLK}-sector blocks fast; on error mark the whole block for retry (orange) and skip.`)
          : t("2단계: 주황 구역만 섹터 하나씩 다시 읽어 실제 불량(빨강)만 남깁니다.", "Phase 2: retry orange areas sector by sector; only true bad sectors (red) remain.")}</span></div>
        <Lens title={t(`${phase}단계`, `Phase ${phase}`)} sub={`${t("확보", "rescued")} ${m.filter((x) => x === "+").length}/${SECT} · ${t("재시도 대기", "pending")} ${m.filter((x) => x === "-").length} · ${t("불량", "bad")} ${m.filter((x) => x === "B").length}`}>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(32, minmax(0, 1fr))", gap: 3 }}>{m.map((s, i) => <div key={i} title={`LBA ${i}: ${s}`} style={{ aspectRatio: "1", background: col[s], borderRadius: 2 }} />)}</div>
        </Lens>
        <Md src={t("실제 엔진에서는 **디스크 이미징** 화면이 같은 전략으로 실습 이미지를 복제하고 맵 파일을 남깁니다. GNU ddrescue 엔진도 고를 수 있습니다.", "In the real product, **Disk Imaging** uses the same strategy and writes a map file; you can also pick the GNU ddrescue engine.")} />
        <a className="btn ghost" href="#/edu/practice/p-imaging" style={{ justifySelf: "start" }}><Icon name="practice" />{t("실제 실습: 불량 섹터 디스크 이미징", "Real practice: image a disk with bad sectors")}</a>
      </div>
    </SimFrame>
  );
}

