import { useEffect, useMemo, useRef, useState } from "react";
import { Cat, type Mood } from "../brand/Cat";
import { Icon } from "../brand/Icons";
import { api, canPickFile, CopyAnew, CopyNotes, fmtBytes, JobBar, Md, pickFile, trainingOf, useApi, useCase, useJob, usePlatform, useSt, useT } from "../lib";
import { Empty, Grade, GRADE_TEXT, hrefOf, Lens, Page, Panel, Sources, Steps, Tabs, VTable } from "../ui";

const KIND: Record<string, [string, string, string]> = { concepts: ["개념", "Concept", "learn"], features: ["전문 기능", "Feature", "bench"], visuals: ["Visual Lab", "Visual Lab", "visual"],
  practice: ["실습", "Practice", "practice"], scenarios: ["사건", "Investigation", "investigate"], assessment: ["평가", "Assessment", "assess"], glossary: ["용어", "Term", "tag"], easy: ["Easy", "Easy", "easy"] };
const LEVEL: [string, string][] = [["입문", "Beginner"], ["중급", "Intermediate"], ["심화", "Advanced"]];
const Dots = ({ n }: { n: number }) => <span aria-label={`level ${n}`} style={{ letterSpacing: 2, color: "var(--accent-ink)" }}>{"●".repeat(n)}<span style={{ color: "var(--border-strong)" }}>{"●".repeat(3 - n)}</span></span>;

export function Related({ items }: { items: any[] }) {
  const { t, tt } = useT();
  if (!items?.length) return null;
  return <Panel title={t("이어서 볼 것", "Keep going")} icon="link">
    <div style={{ display: "grid", gap: 6 }}>{items.map((r) => <a key={r.id} href={hrefOf(r)} className="row" style={{ textDecoration: "none", color: "inherit", padding: "4px 0" }}>
      <Icon name={KIND[r.kind]?.[2] ?? "file"} size={16} /><span style={{ flex: 1 }}>{tt(r.title) || tt(r.q) || r.id}</span><span className={`chip ${r.kind === "visuals" ? "sim" : r.kind === "practice" ? "real" : ""}`}>{t(KIND[r.kind]?.[0] ?? r.kind, KIND[r.kind]?.[1] ?? r.kind)}</span></a>)}</div>
  </Panel>;
}

/* ============================================================== Learning Center */
export function LearnPage({ id }: { id?: string }) {
  const { t, tt } = useT();
  const { data: concepts } = useApi<any[]>("/api/edu/content?kind=concepts");
  const { data: terms } = useApi<any[]>("/api/edu/content?kind=glossary");
  const { data: item } = useApi<any>(id ? `/api/edu/item/${id}` : null, [id]);
  const { data: prog } = useApi<any>("/api/edu/progress");
  const [q, setQ] = useState("");
  const seen = useMemo(() => new Set<string>(JSON.parse(localStorage.getItem("dfc.seen") ?? "[]")), [id]);
  useEffect(() => { if (id && item?.kind === "concepts") { seen.add(id); localStorage.setItem("dfc.seen", JSON.stringify([...seen])); } }, [id, item]);
  if (id && item) {
    if (item.kind === "glossary") return <Page id="learn" title={tt(item.term)} desc={tt(item.def)} actions={<a className="btn ghost" href="#/edu/learn"><Icon name="back" />Learning Center</a>}><Related items={item.related} /></Page>;
    const idx = (concepts ?? []).findIndex((c) => c.id === id);
    const next = concepts?.[idx + 1];
    return (
      <Page id="learn" title={tt(item.title)} desc={<span className="row"><Dots n={item.level} /> {t(...LEVEL[item.level - 1])}
        {item.prereq?.length ? <>· {t("먼저 볼 것", "Before this")}: {item.prereq.map((p: string) => <a key={p} href={`#/edu/learn/${p}`}>{tt(concepts?.find((c) => c.id === p)?.title) || p}</a>)}</> : null}</span>}
        actions={<a className="btn ghost" href="#/edu/learn"><Icon name="back" />{t("개념 지도", "Concept map")}</a>}>
        <div className="grid2" style={{ gridTemplateColumns: "minmax(0, 1fr) 340px", alignItems: "start" }}>
          <div className="stack">
            <Panel><Md src={tt(item.body)} /></Panel>
            {item.example && <Lens title={t("실제 바이트로 보기", "See it in real bytes")} sub={tt(item.example.caption)}>
              <div className="hexv"><div className="r">{(item.example.bytes.match(/../g) ?? []).map((b: string, i: number) => <span key={i} className={`b f ${i % 16 === 7 ? "g" : ""}`}>{b}</span>)}</div></div>
            </Lens>}
            {item.misconceptions?.length > 0 && <Panel title={t("흔한 오해", "Common misconceptions")} icon="alert">
              {item.misconceptions.map((m: any, i: number) => <div key={i} className="row" style={{ alignItems: "flex-start", padding: "4px 0" }}><span className="chip bad">✕</span><span style={{ flex: 1 }}>{tt(m)}{m.fix && <><br /><span className="chip ok" style={{ marginRight: 6 }}>{t("맞는 설명", "in fact")}</span>{tt(m.fix)}</>}</span></div>)}
            </Panel>}
            {item.sources && <Sources items={item.sources} />}
            <div className="say"><Cat mood="think" /><div className="bubble">{t("읽기만 하면 금방 잊어요. 오른쪽의 Visual Lab에서 직접 바꿔 보고, Practice Lab에서 실제 이미지로 확인한 뒤, 왜 그런지 자기 말로 설명해 보세요.",
              "Reading alone fades fast. Change it yourself in a Visual Lab, confirm it on a real image in Practice Lab, then explain why in your own words.")}</div></div>
          </div>
          <div className="stack" style={{ position: "sticky", top: 16 }}>
            <Related items={item.related} />
            {next && <a className="panel pad" href={`#/edu/learn/${next.id}`} style={{ textDecoration: "none", color: "inherit" }}><span className="muted small">{t("다음 개념", "Next concept")}</span><br /><b>{tt(next.title)}</b></a>}
          </div>
        </div>
      </Page>
    );
  }
  const done = (prog?.items ?? []).filter((p: any) => p.best >= .7).map((p: any) => p.item);
  return (
    <Page id="learn">
      <div className="stack">
        <Lens title={t("개념 지도", "Concept map")} sub={t("왼쪽에서 오른쪽으로: 입문 → 중급 → 심화 · 선은 '먼저 알아야 하는 것' · 읽은 개념은 청록색", "Left to right: beginner → advanced · lines = prerequisites · read concepts glow teal")}>
          <ConceptMap concepts={concepts ?? []} seen={seen} />
        </Lens>
        <div className="grid2" style={{ gridTemplateColumns: "minmax(0, 1.4fr) minmax(0, 1fr)" }}>
          <div className="stack">{[1, 2, 3].map((lv) => <Panel key={lv} title={<span className="row"><Dots n={lv} />{t(...LEVEL[lv - 1])}</span>}>
            <div style={{ display: "grid", gap: 2 }}>{(concepts ?? []).filter((c) => c.level === lv).map((c) => <a key={c.id} href={`#/edu/learn/${c.id}`} className="row" style={{ padding: "6px 0", textDecoration: "none", color: "inherit", borderBottom: "1px solid var(--border)" }}>
              {seen.has(c.id) ? <Icon name="check" size={16} className="ok" /> : <Icon name="learn" size={16} />}<span style={{ flex: 1 }}>{tt(c.title)}</span>
              {(c.links ?? []).some((l: string) => done.includes(l)) && <span className="chip ok">{t("실습 통과", "practice passed")}</span>}</a>)}</div>
          </Panel>)}</div>
          <Panel title={t("용어 사전", "Glossary")} icon="tag" right={<input className="in" aria-label={t("용어 검색", "search terms")} placeholder={t("검색", "Search")} value={q} onChange={(e) => setQ(e.target.value)} style={{ width: 160 }} />}>
            <div className="scroll" style={{ maxHeight: 640 }}>{(terms ?? []).filter((g) => (g.term.ko + g.term.en + tt(g.def)).toLowerCase().includes(q.toLowerCase())).map((g) =>
              <div key={g.id} style={{ padding: "8px 0", borderBottom: "1px solid var(--border)" }}><b>{g.term.ko}</b> <span className="muted">{g.term.en}</span>
                <div className="small">{tt(g.def)} {g.links[0] && <a href={`#/edu/learn/${g.links[0]}`}>{t("개념", "concept")}</a>}</div></div>)}</div>
          </Panel>
        </div>
      </div>
    </Page>
  );
}

function ConceptMap({ concepts, seen }: { concepts: any[]; seen: Set<string> }) {
  const { tt } = useT();
  const cols = [1, 2, 3].map((lv) => concepts.filter((c) => c.level === lv));
  const H = Math.max(...cols.map((c) => c.length), 1) * 52 + 16;
  const pos = new Map<string, [number, number]>();
  cols.forEach((col, i) => col.forEach((c, j) => pos.set(c.id, [30 + i * 330, 16 + (j + 0.5) * ((H - 16) / col.length)])));
  return <svg viewBox={`0 0 1000 ${H}`} width="100%" role="img" aria-label="concept map">
    {concepts.flatMap((c) => (c.prereq ?? []).map((p: string) => { const a = pos.get(p), b = pos.get(c.id); if (!a || !b) return null;
      return <path key={p + c.id} d={`M${a[0] + 270} ${a[1]} C${a[0] + 300} ${a[1]} ${b[0] - 30} ${b[1]} ${b[0]} ${b[1]}`} fill="none" stroke="#2A3A4C" strokeWidth="1.5" />; }))}
    {concepts.map((c) => { const [x, y] = pos.get(c.id)!; const on = seen.has(c.id); const title = tt(c.title);
      return <a key={c.id} href={`#/edu/learn/${c.id}`}><g style={{ cursor: "pointer" }}>
        <rect x={x} y={y - 18} width="270" height="36" rx="9" fill={on ? "rgba(53,208,186,.12)" : "#141E29"} stroke={on ? "#35D0BA" : "#2A3A4C"} />
        <text x={x + 14} y={y + 5} fontSize="13" fill={on ? "#35D0BA" : "#DCE4EC"}>{title.length > 30 ? title.slice(0, 29) + "…" : title}</text></g></a>; })}
  </svg>;
}

/* ============================================================== Easy Center */
export function EasyPage({ id }: { id?: string }) {
  const { t, tt } = useT();
  const { data: wiz } = useApi<any[]>("/api/edu/content?kind=easy");
  const w = wiz?.find((x) => x.id === id);
  const ICON: Record<string, string> = { deleted: "undelete", partition: "partition", none: "imaging" };
  if (!w) return (
    <Page id="easy">
      <div className="say" style={{ marginBottom: 18 }}><Cat mood="idle" size={84} /><div className="bubble" style={{ fontSize: 15 }}>
        <b>{t("안녕하세요, 루페예요.", "Hi, I'm Loupe.")}</b> {t("명령어를 몰라도 괜찮아요. 무슨 일이 있었는지 골라 주시면, 전문가가 쓰는 것과 똑같은 엔진으로 한 단계씩 함께 되살려 볼게요. 원본에는 절대 쓰지 않아요.",
          "No commands needed. Tell me what happened and we'll recover it step by step with the same engines the experts use. I never write to the original.")}</div></div>
      <div className="grid3">{(wiz ?? []).map((x) => <a key={x.id} className="panel pad" href={`#/edu/easy/${x.id}`} style={{ textDecoration: "none", color: "inherit", display: "grid", gap: 10 }}>
        <Icon name={ICON[x.scan] ?? "easy"} size={26} /><b style={{ fontSize: 16 }}>{tt(x.title)}</b>
        <span className="muted small">{x.steps.length}{t("단계", " steps")} · {x.steps.map((s: string) => t(STEP[s][0], STEP[s][1])).join(" → ")}</span></a>)}</div>
    </Page>
  );
  return <Wizard w={w} />;
}

const STEP: Record<string, [string, string, string, string, Mood]> = {
  target: ["대상 선택", "Choose target", "복구할 USB·디스크의 이미지를 고르세요. 원본에는 절대 쓰지 않아요.", "Pick the image of the USB or disk. I never write to the original.", "idle"],
  check: ["상태 점검", "Check", "파일시스템·암호화·손상 여부를 보고 가장 안전한 순서를 정할게요.", "I'll check the file system, encryption and damage, and choose the safest order.", "think"],
  image: ["복제본 만들기", "Make a copy", "손상된 장치는 읽을수록 나빠질 수 있어서, 먼저 복제본을 만들어 그걸로 작업해요.", "A damaged device can get worse as it's read, so we copy it first and work on the copy.", "scan"],
  scan: ["찾기", "Scan", "지워진 파일의 흔적을 찾고 있어요.", "Looking for traces of deleted files.", "scan"],
  results: ["결과 보기", "Results", "찾은 파일마다 되살릴 수 있는 정도를 등급으로 알려 드려요.", "Each file gets a grade for how recoverable it is.", "found"],
  recover: ["되살리기", "Recover", "되살린 파일은 안전한 사건 폴더에 저장해요. 원본 장치에는 저장하지 않아요.", "Recovered files go to a safe case folder, never back onto the original.", "scan"],
  verify: ["확인", "Verify", "꺼낸 파일이 실제로 열리는 구조인지 검사했어요.", "I checked whether each recovered file actually opens.", "found"],
};
/* What Loupe says where a wizard does something else than undeleting pictures. */
const SAY: Record<string, Record<string, [string, string]>> = {
  partition: {
    scan: ["파티션 표가 지워져도 파티션의 첫 섹터는 남아 있는 경우가 많아요. 그 흔적을 찾아볼게요.", "Even when the partition table is gone, each partition's first sector often survives. Let's look for it."],
    results: ["찾은 파티션 안에 있는 파일이에요. 원본은 고치지 않고 읽기만 했어요.", "These are the files inside the partition I found. I only read; nothing on the original was repaired."],
  },
  none: { verify: ["복제본이 원본과 같은지 해시로 비교했어요.", "I compared the copy with the original by hash."] },
};
const PRACTICE: Record<string, string> = { deleted: "p-deleted-basic", partition: "p-partition", none: "p-imaging" };

function Wizard({ w }: { w: any }) {
  const { t, tt } = useT();
  const { win } = usePlatform();
  const st = useSt();
  const [i, setI] = useState(0);
  const [path, setPath] = useState("");
  const [err, setErr] = useState("");
  const [jid, setJid] = useState<number | null>(null);
  const job = useJob(jid);
  const step = w.steps[i];
  const ev = st.evId;
  const { c: cur } = useCase();
  const copied = useRef(new Set<number>()), sourceOf = useRef(new Map<number, number>());  // evidence of a copy -> evidence it was made from
  // latest finished job of a kind for the evidence in use: moving between steps or reloading never loses a result
  const finished = useRef<Record<string, any>>({});  // by kind: the case lists a job only once it has been read again, the next step must not say "not done yet" until then
  if (job?.status === "done" && job.result) finished.current[job.kind] = job;
  const last = (kind: string) => {
    const mine = finished.current[kind], listed = cur?.jobs.find((x: any) => x.kind === kind && x.status === "done" && x.params?.evidence_id === ev);
    return mine?.params?.evidence_id === ev && !(listed?.id > mine.id) ? mine : listed;
  };
  const lost = w.scan === "partition";
  const pscan = lost ? last("partition_scan") : null;
  const opening: any[] = (pscan?.result.candidates ?? []).filter((c: any) => c.opens);
  const [pick, setPick] = useState(0);
  const cand = opening[pick] ?? opening[0];
  const inside = useApi<any[]>(lost && cand && ["results", "recover"].includes(step) ? `/api/evidence/${ev}/files?offset=${cand.offset}` : null, [ev, step, cand?.offset]);
  const found = (inside.data ?? []).filter((f) => f.type === "file" && !f.deleted && f.size > 0 && f.inode && !/(^|\/)\$/.test(f.path));
  const tri = useApi<any>(ev ? `/api/evidence/${ev}/triage` : null, [ev]);
  const fsd = useApi<any>(ev ? `/api/evidence/${ev}/fs` : null, [ev]);
  const offset = fsd.data?.filesystems?.find((f: any) => f.fs)?.offset ?? 0;
  const del = useApi<any[]>(["results", "scan", "recover"].includes(step) && w.scan === "deleted" && ev && fsd.data ? `/api/evidence/${ev}/deleted?offset=${offset}` : null, [ev, step, offset]);
  const delError = fsd.error || del.error, delBusy = !del.data && !delError;  // not read yet, or not readable, is not "nothing there"
  const photos = (del.data ?? []).filter((d) => /\.(jpe?g|png|gif)$/i.test(d.name));
  const run = async (kind: string, params: any) => { setErr(""); try { const id = (await api("/api/jobs", { body: { kind, params, case_id: st.caseId } })).id; setJid(id); st.track(id); } catch (e: any) { setErr(e.message); } };
  useEffect(() => setJid(null), [i]);
  useEffect(() => setPick(0), [ev]);
  useEffect(() => { if (job?.status === "done") st.refresh(); }, [job?.id, job?.status]);  // the next steps find the job in the case, also when its card was closed
  // "work on the copy": once the copy is complete it becomes the evidence in use for the following steps. Not one that has a warning
  // (another hash, compared in part, the end missing): registered evidence is never written to again, so the copy could not be
  // continued any more when the source is connected anew.
  const usable = (j: any) => j?.kind === "image" && j.status === "done" && !!j.result?.dest && !(j.result.limits ?? []).length;
  useEffect(() => {
    if (w.scan === "none" || !usable(job) || ![ev, sourceOf.current.get(ev!)].includes(job.params?.evidence_id) || copied.current.has(job.id)) return;
    copied.current.add(job.id);
    api(`/api/cases/${job.case_id}/evidence`, { body: { path: job.result.dest, label: t("복제본", "copy") + ` · ${job.result.dest.split(/[\\/]/).pop()}` } })
      .then((r) => { sourceOf.current.set(r.id, job.params.evidence_id); st.setEvId(r.id); st.refresh(); }, (e) => setErr(e.message));
  }, [job?.id, job?.status]);
  const copying = step === "image" && ["queued", "running"].includes(job?.status);  // leaving now would go on with the original, without a word
  const mood: Mood = job?.status === "running" ? "scan" : job?.status === "failed" ? "lost" : step === "results" && !(lost ? found : photos).length && !(lost ? inside.loading : delBusy) ? "lost" : STEP[step][4];
  return (
    <Page id="easy" title={tt(w.title)} actions={<><a className="btn ghost" href="#/edu/easy"><Icon name="back" />Easy Center</a>
      <a className="btn ghost" href={`#/pro/${w.scan === "partition" ? "partition" : w.scan === "none" ? "imaging" : "deleted"}`}><Icon name="bench" />{t("전문가 화면으로", "Open expert screen")}</a></>}>
      <Steps items={w.steps.map((s: string) => t(STEP[s][0], STEP[s][1]))} at={i} />
      <div className="grid2" style={{ gridTemplateColumns: "220px minmax(0, 1fr)", alignItems: "start" }}>
        <div style={{ display: "grid", justifyItems: "center", gap: 8, position: "sticky", top: 16 }}><Cat mood={mood} size={150} /><span className="muted small">{t("루페", "Loupe")}</span></div>
        <div className="stack">
          <div className="say" style={{ marginLeft: -8 }}><div className="bubble" style={{ fontSize: 15 }}>{SAY[w.scan]?.[step] ? t(...SAY[w.scan][step]) : t(STEP[step][2], STEP[step][3])}</div></div>
          <Panel>
            {step === "target" && <div className="stack">
              <button className="btn" style={{ justifySelf: "start" }} onClick={async () => {
                setErr("");
                try { const r = await api(`/api/edu/practice/${PRACTICE[w.scan]}/start`, { method: "POST" }); st.setCaseId(r.case_id); st.setEvId(r.evidence_id); st.refresh(); setI(1); }
                catch (x: any) { setErr(x.message); }
              }}>
                <Icon name="practice" />{t("연습용 USB 이미지로 해 보기", "Try with a practice USB image")}</button>
              <span className="muted small">{t("또는 내 이미지 파일 경로를 입력하세요", "Or enter the path to your own image file")}</span>
              <form className="row" onSubmit={async (e) => {
                e.preventDefault(); setErr("");
                try {
                  const c = await api("/api/cases", { body: { name: `[Easy] ${tt(w.title)}` } });
                  const r = await api(`/api/cases/${c.id}/evidence`, { body: { path } });
                  st.setCaseId(c.id); st.setEvId(r.id); st.refresh(); st.track(r.hash_job); setI(1);
                } catch (x: any) { setErr(x.message); }
              }}>
                <input className="in mono" style={{ flex: 1 }} aria-label={t("이미지 경로", "image path")} placeholder={win ? "D:\\evidence\\usb.dd" : "/home/me/usb.dd"} value={path} onChange={(e) => setPath(e.target.value)} />
                {canPickFile && <button type="button" className="btn ghost" onClick={async () => { const p = await pickFile(); if (p) setPath(p); }}><Icon name="file" />{t("파일 찾기", "Browse")}</button>}
                <button className="btn ghost">{t("이 파일 사용", "Use this file")}</button>
              </form>
            </div>}
            {step === "check" && tri.loading && !tri.data && <p className="muted" style={{ margin: 0 }}>{t("살펴보는 중…", "Checking…")}</p>}
            {step === "check" && tri.error && <p className="err">{tri.error}</p>}
            {step === "check" && tri.data && <div className="stack">
              <ul style={{ margin: 0, paddingLeft: 18 }}>{tri.data.facts.map((f: any, k: number) => <li key={k}>{tt(f)}</li>)}</ul>
              <p style={{ margin: 0 }}><b>{t("추천 순서", "Recommended order")}</b>: {tri.data.steps.map((s: any) => s.do).join(" → ")}</p></div>}
            {step === "image" && <><button className="btn" onClick={() => run("image", { evidence_id: sourceOf.current.get(ev!) ?? ev, simulate_lab: cur?.kind === "training" })}><Icon name="imaging" />{t("복제본 만들기", "Make the copy")}</button><JobBar job={job} /><CopyAnew job={job} submit={run} />
              {job?.status === "done" && <CopyNotes r={job.result} />}
              {job?.status === "done" && <p className={`chip ${job.gaps ? "warn" : "ok"}`}>{job.result.bad_bytes ? t(`복제 완료 · 읽지 못한 곳 ${fmtBytes(job.result.bad_bytes)}`, `Copy done · ${fmtBytes(job.result.bad_bytes)} unreadable`) : t("복제 완료", "Copy done")} · SHA-256 {job.result.sha256?.slice(0, 16)}…</p>}
              {job?.status === "done" && w.scan !== "none" && <p className="muted small">{usable(job) ? t("다음 단계부터는 이 복제본으로 작업해요.", "The next steps work on this copy.")
                : t("확인이 필요한 복제본이라 다음 단계에 쓰지 않아요. 지금 넘어가면 원본을 읽기 전용으로 살펴봐요.", "This copy has to be checked first, so the next steps do not use it. Going on now reads the original, read-only.")}</p>}</>}
            {step === "scan" && w.scan === "deleted" && <p style={{ margin: 0, fontSize: 16 }}>{delBusy ? t("찾는 중…", "Scanning…") : !delError && <>{t("지워진 사진", "Deleted pictures found")}: <b style={{ fontSize: 22 }}>{photos.length}</b></>}</p>}
            {["scan", "results", "recover"].includes(step) && w.scan === "deleted" && delError && <p className="err">{delError}</p>}
            {step === "scan" && lost && <><button className="btn" onClick={() => run("partition_scan", { evidence_id: ev })}><Icon name="search" />{t("사라진 파티션 찾기", "Find lost partitions")}</button><JobBar job={job} />
              {pscan && !pscan.result.candidates.length && <p className="chip warn">{t("찾은 파티션이 없어요. 전문가 화면의 카빙을 시도해 보세요.", "No partition found. Try carving in the expert screens.")}</p>}
              {pscan && <ul>{pscan.result.candidates.map((c: any, k: number) => <li key={k}>{c.fs} — {t("시작 위치", "starts at")} LBA {c.start_lba}, {c.opens ? t(`파일 ${c.preview_files}개가 보여요`, `${c.preview_files} entries visible`) : t("열리지 않아요", "does not open")}</li>)}</ul>}</>}
            {step === "results" && lost && <FoundFiles {...{ pscan, opening, cand, pick, setPick, found, inside }} />}
            {step === "recover" && lost && <><button className="btn" disabled={!found.length || job?.status === "running"} onClick={() => run("recover_deleted", { evidence_id: ev, offset: cand.offset, inodes: found.map((f) => f.inode) })}>
              <Icon name="undelete" />{t(`파일 ${found.length}개 꺼내기 (${fmtBytes(found.reduce((n, f) => n + f.size, 0))})`, `Copy out ${found.length} files (${fmtBytes(found.reduce((n, f) => n + f.size, 0))})`)}</button>
              {!found.length && !inside.loading && <p className="muted small">{t("먼저 '찾기'에서 파티션을 찾아 주세요.", "Find the partition in the Scan step first.")}</p>}<JobBar job={job} /></>}
            {step === "results" && !lost && (photos.length ? <table className="tbl"><tbody>{photos.map((d, k) => <tr key={k}><td><Grade g={d.grade} /></td><td>{d.name}</td><td className="num">{fmtBytes(d.size)}</td><td>{t(GRADE_TEXT[d.grade][0], GRADE_TEXT[d.grade][1])}</td></tr>)}</tbody></table>
              : delBusy ? <p className="muted">{t("찾는 중…", "Scanning…")}</p> : !delError && <Empty mood="lost" title={t("지워진 사진이 보이지 않아요", "No deleted pictures found")}>{t("전문가 화면의 카빙을 시도해 보세요.", "Try carving in the expert screens.")}</Empty>)}
            {step === "recover" && !lost && <><button className="btn" disabled={!photos.some((d) => d.grade !== "C" && d.inode)} onClick={() => run("recover_deleted", { evidence_id: ev, offset, inodes: photos.filter((d) => d.grade !== "C" && d.inode).map((d) => d.inode) })}>
              <Icon name="undelete" />{t(`사진 ${photos.filter((d) => d.grade !== "C" && d.inode).length}장 되살리기`, `Recover ${photos.filter((d) => d.grade !== "C" && d.inode).length} pictures`)}</button>
              <p className="muted small">{t("이미 덮어써진(C) 사진은 되살려도 원래 사진이 아니라서 빼 두었어요.", "Overwritten (C) pictures are left out; they would not be the original.")}</p><JobBar job={job} /></>}
            {step === "verify" && (w.scan === "none" ? <VerifyCopy j={last("image")} /> : <VerifyLast j={last("recover_deleted")} />)}
            {err && <p className="err">{err}</p>}
          </Panel>
          <div className="row">
            <button className="btn ghost" disabled={i === 0 || copying} onClick={() => setI(i - 1)}><Icon name="back" />{t("이전", "Back")}</button>
            <button className="btn" disabled={i === w.steps.length - 1 || (step === "target" && !ev) || copying} onClick={() => setI(i + 1)}>{t("다음", "Next")}<Icon name="chev" /></button>
          </div>
        </div>
      </div>
    </Page>
  );
}

function FoundFiles({ pscan, opening, cand, pick, setPick, found, inside }: any) {
  const { t } = useT();
  if (!pscan) return <Empty mood="idle" title={t("아직 찾지 않았어요", "Not scanned yet")}>{t("이전 단계에서 '사라진 파티션 찾기'를 눌러 주세요.", "Go back one step and press 'Find lost partitions'.")}</Empty>;
  if (!cand) return <Empty mood="lost" title={t("열리는 파티션이 없어요", "No partition opens")}>{t("전문가 화면의 카빙을 시도해 보세요.", "Try carving in the expert screens.")}</Empty>;
  return <div className="stack">
    <div className="row"><b>{cand.fs}</b><span className="mono small">LBA {cand.start_lba}</span>
      {opening.length > 1 && <select className="in" value={pick} onChange={(e) => setPick(+e.target.value)} aria-label={t("파티션 고르기", "choose partition")}>{opening.map((c: any, k: number) => <option key={k} value={k}>{c.fs} · LBA {c.start_lba}</option>)}</select>}
      <span className="spacer" /><span className="muted small">{t(`파일 ${found.length}개`, `${found.length} files`)}</span></div>
    {inside.error && <p className="err">{inside.error}</p>}
    {inside.loading ? <p className="muted">{t("읽는 중…", "Reading…")}</p> : <VTable rows={found} height={Math.min(360, 60 + found.length * 34)} cols={[{ h: t("파일", "File"), w: "minmax(0,1fr)", r: (f: any) => <span title={f.path}>{f.path}</span> }, { h: t("크기", "Size"), w: "110px", cls: "num", r: (f: any) => fmtBytes(f.size) }]}
      empty={<p className="muted" style={{ padding: 12 }}>{t("파일이 없어요. 지워진 파일은 전문가 화면에서 볼 수 있어요.", "No files here. Deleted files are shown in the expert screens.")}</p>} />}
  </div>;
}

/** The imaging wizard's last step: is the copy the same as the original, and if not, exactly why. */
function VerifyCopy({ j }: { j: any }) {
  const { t } = useT();
  const { ev } = useCase("context");
  if (!j) return <p className="muted">{t("먼저 '복제본 만들기'를 실행하세요.", "Make the copy first.")}</p>;
  const r = j.result, same = !!ev?.sha256 && r.sha256 === ev.sha256;
  return <div className="stack">
    <div className="row"><span className={`chip ${r.bad_bytes ? "warn" : same ? "ok" : ev?.sha256 ? "bad" : ""}`}>{r.bad_bytes ? (same ? t("읽지 못한 곳이 있어요", "some areas could not be read") : t("읽지 못한 곳이 있어 원본과 달라요", "differs: some areas could not be read"))
      : same ? t("원본과 똑같아요", "identical to the original") : ev?.sha256 ? t("원본과 달라요", "differs from the original") : t("원본 해시를 계산하는 중이에요", "the original is still being hashed")}</span></div>
    {r.bad_bytes > 0 && <p style={{ margin: 0 }}>{t(`${(r.bad_sectors ?? []).length}곳, 모두 ${fmtBytes(r.bad_bytes)}를 읽지 못해 0으로 채웠어요. 나머지는 그대로 복제했어요.`, `${(r.bad_sectors ?? []).length} areas (${fmtBytes(r.bad_bytes)}) could not be read and were filled with zeros. Everything else was copied as is.`)}{same && t(" 이 이미지에서는 그 자리가 원래 0이라 해시가 같게 나왔어요.", " In this image those areas were zeros already, so the hashes match.")}</p>}
    <div className="mono small" style={{ overflowWrap: "anywhere" }}>{t("원본", "original")} {ev?.sha256 ?? "…"}<br />{t("복제본", "copy")} {r.sha256}<br />{r.dest}</div>
  </div>;
}

function VerifyLast({ j: last }: { j: any }) {
  const { t } = useT();
  // A job of this visit comes with its files. One from the case, which names its jobs without them, is read.
  const had = last?.result?.files ? last : null;
  const whole = useJob(last && !had ? last.id : null);
  const j = had ?? (whole?.id === last?.id ? whole : null);
  if (last && !j?.result) return <p className="muted">{t("읽는 중…", "Reading…")}</p>;
  if (!j) return <p className="muted">{t("먼저 '되살리기'를 실행하세요.", "Run the recovery step first.")}</p>;
  return <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(160px, 1fr))", gap: 10 }}>{j.result.files.map((f: any, k: number) => <a key={k} className="panel" style={{ padding: 8, textDecoration: "none", color: "inherit" }} href={`/api/files?path=${encodeURIComponent(f.out)}`} target="_blank">
    {/\.(jpe?g|png|gif)$/i.test(f.out) && <img src={`/api/files?path=${encodeURIComponent(f.out)}`} alt="" style={{ width: "100%", aspectRatio: "4/3", objectFit: "cover", borderRadius: 6 }} />}
    <div className="small" style={{ marginTop: 6 }}>{f.path?.split("/").pop()}</div>
    {f.valid.ok ? <span className="chip ok">{t("정상적으로 열려요", "opens correctly")}</span> : f.valid.ok === null ? <span className="chip outline">{t("이 형식은 검사하지 않아요", "no check for this type")}</span> : <span className="chip bad">{t("손상됨", "damaged")}</span>}</a>)}</div>;
}

/* ============================================================== Practice Lab */
const PHASES: [string, string][] = [["이해", "Understand"], ["실습", "Practise"], ["검증", "Verify"], ["설명", "Explain"]];

export function PracticePage({ id }: { id?: string }) {
  const { t, tt } = useT();
  const st = useSt();
  const { data: tasks } = useApi<any[]>("/api/edu/content?kind=practice");
  const { data: item } = useApi<any>(id ? `/api/edu/item/${id}` : null, [id]);
  const { data: prog } = useApi<any>("/api/edu/progress", [id]);
  const [hints, setHints] = useState(0);
  const [res, setRes] = useState<any>(null);
  const [lba, setLba] = useState("");
  const [err, setErr] = useState("");
  const [why, setWhy] = useState("");
  const [ex, setEx] = useState<any>(null);
  const { c } = useCase();
  useEffect(() => { setHints(0); setRes(null); setEx(null); setWhy(""); }, [id]);
  const best = (k: string) => (prog?.items ?? []).find((p: any) => p.item === k)?.best;
  if (!id || !item) return (
    <Page id="practice">
      <div className="say" style={{ marginBottom: 16 }}><Cat mood="idle" /><div className="bubble">{t("실습 이미지는 정답이 알려진 진짜 디스크 이미지예요. 전문가 화면 그대로, 같은 엔진으로 풀고 자동 채점을 받은 뒤, 마지막에 왜 그런 결과가 나왔는지 자기 말로 설명해요.",
        "Practice images are real disk images with known answers. Solve them in the same expert screens with the same engines, get graded, then explain in your own words why the result happened.")}</div></div>
      <div className="grid3">{(tasks ?? []).sort((a, b) => a.level - b.level).map((x) => { const b = best(x.id), e = best(`${x.id}:explain`);
        return <a key={x.id} href={`#/edu/practice/${x.id}`} className="panel pad" style={{ textDecoration: "none", color: "inherit", display: "grid", gap: 8, boxShadow: b != null && b >= .7 ? "inset 3px 0 0 var(--ok)" : undefined }}>
          <div className="row" style={{ justifyContent: "space-between" }}><Dots n={x.level} /><span className="chip real">{t("실제 이미지", "real image")}</span></div>
          <b style={{ fontSize: 15 }}>{tt(x.title)}</b><span className="muted small">{tt(x.objective)}</span>
          <div className="row small" style={{ gap: 6 }}>{b != null ? <span className={`chip ${b >= .7 ? "ok" : "warn"}`}>{t("결과", "result")} {Math.round(b * 100)}%</span> : <span className="chip outline">{t("미도전", "not tried")}</span>}
            {e != null && <span className={`chip ${e >= .75 ? "ok" : "warn"}`}>{t("설명", "explain")} {Math.round(e * 100)}%</span>}</div></a>; })}</div>
    </Page>
  );
  // cases of 0.6.0 and older carry no id, only the title they were made with
  const about = trainingOf(c), myCase = c && (about ? about.practice === item.id : c.kind === "training" && c.name === `[실습] ${item.title.ko}`) ? c : null;
  const recJobs = (myCase?.jobs ?? []).filter((j: any) => ["recover_deleted", "carve"].includes(j.kind) && j.status === "done");
  const imgJob = (myCase?.jobs ?? []).find((j: any) => j.kind === "image" && j.status === "done");
  const grade = async (body: any) => { setErr(""); try { setRes(await api(`/api/edu/practice/${id}/grade`, { body })); } catch (e: any) { setErr(e.message); } };
  const phase = ex ? 4 : res ? 3 : myCase ? 1 : 0;
  const tools: string[] = item.tools, both = item.submit.length > 1;
  const TOOL: Record<string, [string, string, string]> = { deleted: ["삭제 파일 복구", "Deleted Recovery", "undelete"], disk: ["디스크 탐색기", "Disk Explorer", "disk"], hex: ["Hex 뷰어", "Hex viewer", "hex"],
    carving: ["파일 카빙", "File Carving", "carve"], partition: ["파티션 복구", "Partition Recovery", "partition"], imaging: ["디스크 이미징", "Disk Imaging", "imaging"] };
  return (
    <Page id="practice" title={tt(item.title)} extra={<span className="chip real">{t("실제 이미지 · 실제 엔진", "real image · real engine")}</span>} desc={tt(item.objective)}
      actions={<a className="btn ghost" href="#/edu/practice"><Icon name="back" />Practice Lab</a>}>
      <Steps items={PHASES.map((p) => t(...p))} at={Math.min(phase, 3)} />
      <div className="grid2" style={{ gridTemplateColumns: "minmax(0, 1fr) 340px", alignItems: "start" }}>
        <div className="stack">
          <Panel title={t("1. 상황 이해", "1. Understand the situation")} icon="learn">
            <p style={{ marginTop: 0 }}>{tt(item.background)}</p>
            <p className="small muted" style={{ marginBottom: 0 }}>{t("제공 자료", "Provided")}: <span className="mono">{item.lab}.img</span> · {t("같은 시드로 언제나 같은 이미지가 만들어집니다", "always the same image from the same seed")}</p>
          </Panel>
          <Panel title={t("2. 실제 도구로 풀기", "2. Solve with the real tools")} icon="bench">
            {!myCase ? <button className="btn" onClick={async () => { const r = await api(`/api/edu/practice/${id}/start`, { method: "POST" }); st.setCaseId(r.case_id); st.setEvId(r.evidence_id); st.refresh(); }}>
              <Icon name="play" />{t("실습 시작 (실습 사건과 이미지 생성)", "Start (creates a training case and image)")}</button>
              : <div className="stack" style={{ gap: 10 }}>
                <span className="small">{t("실습 사건", "Training case")} <b>#{myCase.id}</b> {t("이 열려 있습니다. 아래 화면에서 작업한 뒤 돌아오세요.", "is open. Work in these screens, then come back.")}</span>
                <div className="row">{tools.map((k, i) => <a key={k} className={`btn ${i ? "ghost" : ""}`} href={`#/pro/${k}`}><Icon name={TOOL[k][2]} />{t(TOOL[k][0], TOOL[k][1])}</a>)}</div>
                <span className="small muted">{t(`이 사건의 완료된 작업: 복구·카빙 ${recJobs.length}개${imgJob ? ", 이미징 1개" : ""}`, `Finished jobs in this case: ${recJobs.length} recovery/carving${imgJob ? ", 1 imaging" : ""}`)}</span>
              </div>}
            <div style={{ marginTop: 14 }}>
              {item.hints.slice(0, hints).map((h: any, k: number) => <div key={k} className="learn" style={{ marginBottom: 6 }}><Icon name="bulb" /><span><b>{t("힌트", "Hint")} {k + 1}</b> · {tt(h)}</span></div>)}
              {hints < item.hints.length && <button className="btn ghost small" onClick={() => setHints(hints + 1)}><Icon name="bulb" />{t(`힌트 보기 (${hints}/${item.hints.length})`, `Show a hint (${hints}/${item.hints.length})`)}</button>}
            </div>
          </Panel>
          <Panel title={t("3. 결과 검증 (자동 채점)", "3. Verify the result (auto-graded)")} icon="check">
            {item.submit.includes("lba") ? <form className="row" onSubmit={(e) => { e.preventDefault(); grade({ start_lba: Number(lba), ...(both && { job_ids: recJobs.map((j: any) => j.id) }) }); }}>
              <input className="in mono" aria-label={t("시작 LBA", "start LBA")} placeholder={t("찾은 시작 LBA", "Start LBA you found")} value={lba} onChange={(e) => setLba(e.target.value)} /><button className="btn" disabled={both && !recJobs.length}><Icon name="check" />{both ? t(`LBA와 복구 작업 ${recJobs.length}개 제출`, `Submit the LBA and ${recJobs.length} recovery jobs`) : t("채점", "Grade")}</button></form>
              : item.submit.includes("imaging") ? <button className="btn" disabled={!imgJob} onClick={() => grade({ bad_sectors: imgJob.result.bad_sectors })}><Icon name="check" />{t("최근 이미징 결과로 채점", "Grade the latest imaging run")}</button>
                : <button className="btn" disabled={!recJobs.length} onClick={() => grade({ job_ids: recJobs.map((j: any) => j.id) })}><Icon name="check" />{t(`복구 작업 ${recJobs.length}개 제출`, `Submit ${recJobs.length} recovery jobs`)}</button>}
            {err && <p className="err">{err}</p>}
            {res && <div style={{ marginTop: 12 }} className="stack">
              <div className="row"><Cat mood={res.score >= .7 ? "found" : "lost"} size={48} /><b style={{ fontSize: 26 }}>{Math.round(res.score * 100)}{t("점", "%")}</b>
                <span className="muted small">{t("정답 매니페스트(원본 해시)와 비교", "compared against the answer manifest (original hashes)")}</span></div>
              {res.found.map((f: any, k: number) => <div key={k} className="row small"><span className="chip ok">{t("찾음", "found")}</span><span className="mono">{f.path}</span></div>)}
              {res.missed.map((f: any, k: number) => <div key={k} className="row small"><span className="chip bad">{t("놓침", "missed")}</span><span className="mono">{f.path}</span><span className="muted">{tt(f.why)}</span></div>)}
              {res.files && <Results f={res.files} />}
              {res.notes.map((n: any, k: number) => <p key={k} className="muted small" style={{ margin: 0 }}>{tt(n)}</p>)}
            </div>}
          </Panel>
          <Panel title={t("4. 왜 그런지 설명하기", "4. Explain why")} icon="bulb">
            {!res ? <p className="muted" style={{ margin: 0 }}>{t("채점을 받은 뒤에 열립니다. 결과를 보고 원인을 스스로 설명해야 진짜로 이해한 것입니다.", "Opens after grading. Explaining the cause yourself is how you know you understood.")}</p>
              : item.explain ? <div className="stack">
                <b>{tt(item.explain.q)}</b>
                <textarea className="in" rows={5} value={why} onChange={(e) => setWhy(e.target.value)} aria-label={t("내 설명", "my explanation")}
                  placeholder={t("내 말로 설명하세요. 무엇을 봤고(근거), 그래서 어떤 일이 있었는지(원인).", "In your own words: what you saw (evidence) and what therefore happened (cause).")} />
                <div className="row"><button className="btn" disabled={why.trim().length < 15} onClick={async () => setEx(await api(`/api/edu/practice/${id}/explain`, { body: { text: why, case_id: myCase?.id } }))}><Icon name="check" />{t("설명 제출", "Submit explanation")}</button>
                  {myCase && <span className="muted small">{t("제출한 설명은 실습 사건의 메모(발견 사항)로도 저장됩니다.", "Your explanation is also saved as a finding in the training case notes.")}</span>}</div>
                {ex && <div className="grid2">
                  <div className="panel pad"><div className="row" style={{ marginBottom: 6 }}><b>{t("내 설명이 다룬 핵심", "Key ideas you covered")}</b><span className={`chip ${ex.score >= .75 ? "ok" : "warn"}`}>{Math.round(ex.score * 100)}%</span></div>
                    <div className="row" style={{ gap: 4 }}>{ex.covered.map((k: any) => <span key={tt(k)} className="chip ok"><Icon name="check" />{tt(k)}</span>)}{ex.missing.map((k: any) => <span key={tt(k)} className="chip outline">{tt(k)}?</span>)}</div>
                    <p className="muted small" style={{ marginBottom: 0 }}>{tt(ex.note)}</p></div>
                  <div className="panel pad" style={{ boxShadow: "inset 3px 0 0 var(--amber)" }}><b>{t("모범 설명", "Model explanation")}</b><p style={{ marginBottom: 0 }}>{tt(ex.model)}</p></div>
                </div>}
              </div> : <div className="learn"><Icon name="bulb" /><span><b>{t("해설", "Explanation")}</b>: {tt(item.explanation)}</span></div>}
          </Panel>
        </div>
        <div className="stack" style={{ position: "sticky", top: 16 }}><Related items={item.related} /></div>
      </div>
    </Page>
  );
}

/** What was handed in, sorted by whether it equals an original. The score only counts what was found; this says what the rest is. */
function Results({ f }: { f: any }) {
  const { t, tt } = useT();
  const groups: [string, string, string, any[]][] = [["ok", t("맞은 파일 (원본과 해시가 같음)", "Right files (hash equals the original)"), "check", f.same], ["warn", t("원본과 다른 파일", "Files that differ from every original"), "alert", f.different], ["", t("지우지 않은 파일", "Files that were never deleted"), "file", f.live]];
  return <div className="stack" style={{ gap: 8 }}><b className="small">{t(`제출한 파일 ${f.handed_in}개 · 찾아야 할 파일 ${f.targets}개`, `${f.handed_in} files handed in · ${f.targets} to be found`)}</b>
    {groups.filter((g) => g[3].length).map(([tone, name, icon, list]) => <div key={name} className="panel pad" style={{ padding: "8px 12px" }}><span className={`chip ${tone}`}><Icon name={icon} />{name} {list.length}</span>
      <ul style={{ margin: "6px 0 0", paddingLeft: 18 }}>{list.map((x: any, i: number) => <li key={i} className="small"><span className="mono">{x.name}</span>{x.original && x.original.split("/").pop() !== x.name && <span className="mono muted"> = {x.original}</span>}{(i === 0 || tt(x.why) !== tt(list[i - 1].why)) && <><br /><span className="muted">{tt(x.why)}</span></>}</li>)}</ul></div>)}</div>;
}

/* ============================================================== Investigation Lab */
export function InvestigationPage({ id }: { id?: string }) {
  const { t, tt } = useT();
  const st = useSt();
  const { c } = useCase();
  const { data: list, error } = useApi<any[]>("/api/edu/content?kind=scenarios");
  const s = list?.find((x) => x.id === id);
  const { data: item } = useApi<any>(id ? `/api/edu/item/${id}` : null, [id]);
  const { data: prog } = useApi<any>(id ? null : "/api/edu/progress");
  const [ans, setAns] = useState<Record<string, { answer: string; evidence: string[] }>>({});
  const [res, setRes] = useState<any>(null);
  const [more, setMore] = useState("");
  const [err, setErr] = useState("");
  if (!id && list) return <Page id="investigation">
    <div className="grid3">{[...list].sort((a, b) => a.level - b.level || a.duration_min - b.duration_min || (a.id < b.id ? -1 : 1)).map((x) => { const b = (prog?.items ?? []).find((p: any) => !p.old && p.item.split("@")[0] === x.id)?.best;
      return <a key={x.id} href={`#/edu/investigation/${x.id}`} className="panel pad" style={{ textDecoration: "none", color: "inherit", display: "grid", gap: 8, alignContent: "start" }}><div className="row" style={{ justifyContent: "space-between" }}><Dots n={x.level} /><span className="chip sim">{t("가상 사건 · 교육용 표본", "fictional case · training samples")}</span></div>
        <b style={{ fontSize: 15 }}>{tt(x.title)}</b><span className="muted small">{t(`질문 ${x.questions.length}개 · ${x.duration_min}분`, `${x.questions.length} questions · ${x.duration_min} min`)}</span><div className="row small">{b != null ? <span className={`chip ${b >= .7 ? "ok" : "warn"}`}>{t("결과", "result")} {Math.round(b * 100)}%</span> : <span className="chip outline">{t("미도전", "not tried")}</span>}</div></a>; })}</div></Page>;
  if (!s) return <Page id="investigation"><Empty mood={error || list ? "lost" : "think"} title={error ? t("시나리오를 읽지 못했습니다", "Could not load scenarios")
    : list ? t("그런 시나리오가 없습니다", "No such scenario") : t("시나리오를 불러오는 중", "Loading scenarios")}>{error}</Empty></Page>;
  const about = trainingOf(c), mine = about?.scenario === s.id ? c : null, older = !!mine && (about.rev ?? 1) !== (s.rev ?? 1);
  const cite = (qid: string, eid: string, on: boolean) => { const cur = ans[qid] ?? { answer: "", evidence: [] }; setAns({ ...ans, [qid]: { ...cur, evidence: on ? [...cur.evidence, eid] : cur.evidence.filter((x) => x !== eid) } }); };
  return (
    <Page id="investigation" title={tt(s.title)} actions={<a className="btn ghost" href="#/edu/investigation"><Icon name="back" />{t("사건 목록", "All investigations")}</a>} extra={s.simulated ? <span className="chip sim">{t("가상 사건 · 교육용 표본", "fictional case · training samples")}</span> : undefined}
      desc={<span className="row"><Dots n={s.level} /> {s.duration_min}{t("분", " min")} · {s.skills.join(", ")}</span>}>
      <div className="grid2" style={{ gridTemplateColumns: "minmax(0, 1fr) minmax(0, 1.2fr)", alignItems: "start" }}>
        <div className="stack">
          <Panel title={t("사건 개요", "Briefing")} icon="cases"><Md src={tt(s.briefing)} />
            {!mine ? <button className="btn" onClick={async () => { const r = await api(`/api/edu/scenario/${s.id}/start`, { method: "POST" }); st.setCaseId(r.case_id); st.setEvId(r.evidence[0]); st.refresh(); }}><Icon name="play" />{t("사건 맡기 (증거 생성)", "Take the case (creates evidence)")}</button>
              : <a className="btn ghost" href="#/pro/case"><Icon name="workspace" />{t("사건 작업공간에서 조사", "Investigate in the case workspace")}</a>}
            {older && <p className="small muted" style={{ marginBottom: 0 }}><span className="chip warn">{t("이전 판의 사건", "older case")}</span> {t("이 사건은 질문을 고치기 전에 만들었습니다. 증거는 같고, 사건에 적힌 개요는 예전 문구 그대로 둡니다.", "This case was made before the questions were corrected. The evidence is the same; the briefing in the case stays as it was.")}</p>}</Panel>
          <Lens title={t("증거 보드", "Evidence board")} sub={t("질문에 답할 때 근거로 연결할 증거", "Evidence to cite when answering")}>
            <div style={{ display: "grid", gap: 8 }}>{s.evidence.map((e: any) => { const real = mine?.evidence.find((x: any) => x.label === e.id);
              return <div key={e.id} style={{ display: "flex", gap: 10, alignItems: "center", padding: "8px 10px", border: "1px solid var(--lens-line)", borderRadius: 10 }}>
                <Icon name={e.kind === "pcap" ? "network" : "disk"} size={18} /><span style={{ flex: 1 }}><b style={{ color: "#fff" }}>{e.id}</b> <span className="small">{e.desc ?? e.lab ?? ""}</span></span>
                {real && <a className="chip" href={e.kind === "pcap" ? "#/pro/network" : `#/pro/${e.open ?? "disk"}`} onClick={() => st.setEvId(real.id)}>{t("열기", "open")}</a>}</div>; })}</div>
          </Lens>
          {s.excerpt && <HttpExcerpt frames={s.excerpt} />}
          {item && <Related items={item.related} />}
        </div>
        <Panel title={t("조사 질문", "Questions")} icon="investigate" sub={t("근거 없는 정답은 절반 점수", "correct without cited evidence = half credit")}>
          <div className="stack">{s.questions.map((q: any, n: number) => { const r = res?.questions.find((x: any) => x.id === q.id);
            return <div key={q.id} className="panel pad" style={{ boxShadow: r ? `inset 3px 0 0 ${r.correct ? (r.evidence_cited ? "var(--ok)" : "var(--warn)") : "var(--danger)"}` : undefined }}>
              <p style={{ margin: "0 0 8px" }}><b>Q{n + 1}.</b> {tt(q.q)}</p>
              {q.options ? <div role="radiogroup" aria-label={`Q${n + 1}`} style={{ display: "grid", gap: 6 }}>{q.options.map((o: any) => <label key={o.id} className={`opt ${ans[q.id]?.answer === o.id ? "on" : ""}`}>
                <input type="radio" name={q.id} checked={ans[q.id]?.answer === o.id} onChange={() => setAns({ ...ans, [q.id]: { evidence: ans[q.id]?.evidence ?? [], answer: o.id } })} /> {tt(o)}</label>)}</div>
                : <input className="in" style={{ width: "100%" }} aria-label={`Q${n + 1}`} value={ans[q.id]?.answer ?? ""} placeholder={t("읽은 값을 그대로", "The value as you read it")}
                  onChange={(e) => setAns({ ...ans, [q.id]: { evidence: ans[q.id]?.evidence ?? [], answer: e.target.value } })} />}
              <div className="row" style={{ marginTop: 8, gap: 6 }}><span className="muted small">{t("근거", "Evidence")}:</span>
                {s.evidence.map((ev: any) => { const on = ans[q.id]?.evidence?.includes(ev.id) ?? false;
                  return <button key={ev.id} className={`chip ${on ? "amber on" : "outline"}`} aria-pressed={on} onClick={() => cite(q.id, ev.id, !on)}><Icon name="link" />{ev.id}</button>; })}</div>
              {q.where && !r?.correct && <details className="small" style={{ marginTop: 8 }}><summary>{t("위치 힌트", "Where to look")}</summary><p style={{ margin: "4px 0 0" }}>{tt(q.where)}</p></details>}
              {r && <p className="small" style={{ margin: "8px 0 0" }}><span className={`chip ${r.correct ? "ok" : "bad"}`}>{r.points}</span> {tt(r.feedback)}
                {r.evidence_fits === false && <><br /><span className="chip warn">{t("근거 확인 필요", "check the evidence")}</span> {t("고른 증거에는 이 답의 근거가 다 있지 않습니다. 점수는 그대로입니다.", "The evidence you cited does not hold everything this answer needs. The points stay the same.")}</>}</p>}
            </div>; })}
            {s.followup && <div className="panel pad"><p style={{ margin: "0 0 8px" }}>{tt(s.followup.q)}</p>
              <textarea className="in" rows={2} style={{ width: "100%" }} value={more} onChange={(e) => setMore(e.target.value)} aria-label={tt(s.followup.q)} />{!mine && more.trim() && <p className="small muted" style={{ margin: "6px 0 0" }}>{t("이 글은 사건을 맡은 뒤 제출해야 그 사건의 메모로 남습니다.", "This text is kept as a note of the case only if you take the case before submitting.")}</p>}</div>}
            <div className="row"><button className="btn" onClick={async () => { setErr(""); try { setRes(await api(`/api/edu/scenario/${s.id}/grade`, { body: { answers: ans, followup: more, case_id: mine?.id } })); } catch (e: any) { setErr(e.message); } }}><Icon name="check" />{t("결론 제출", "Submit conclusions")}</button>
              {res && <><Cat mood={res.score >= .7 ? "found" : "think"} size={40} /><b style={{ fontSize: 22 }}>{Math.round(res.score * 100)}{t("점", "%")}</b></>}{err && <span className="err">{err}</span>}</div>
            {res && <p className="small muted" style={{ margin: 0 }}>{t("점수는 답과 근거 제출 여부만 봅니다. 설명이 맞는지는 사람이 읽어야 합니다.", "The points only cover the answers and whether evidence was handed in. Whether the reasoning holds has to be read by a person.")}</p>}
            {res?.report && <details><summary>{t("모범 보고서 보기", "Show a model report")}</summary><Md src={tt(res.report)} /></details>}
          </div>
        </Panel>
      </div>
    </Page>
  );
}

/** The network screen lists requests only. What the answers to them held is shown here, as read from the sample. */
function HttpExcerpt({ frames }: { frames: any[] }) {
  const { t } = useT();
  return <Panel title={t("통신 기록 발췌", "Excerpt of the traffic")} icon="network" sub={t("표본에서 미리 읽은 값 · 이 PC는 10.20.0.15", "read from the sample beforehand · this PC is 10.20.0.15")} flush>
    <table className="tbl"><thead><tr><th>{t("프레임", "Frame")}</th><th>{t("방향", "Direction")}</th><th>{t("첫 줄", "First line")}</th><th className="num">{t("본문", "Body")}</th></tr></thead>
      <tbody>{frames.map((f) => <tr key={f.n}><td className="mono">{f.n}</td><td className="small">{f.http === "request" ? t("PC → 서버", "PC → server") : t("서버 → PC", "server → PC")}<br /><span className="mono muted">{f.src} → {f.dst}</span></td>
        <td className="mono" style={{ overflowWrap: "anywhere" }}>{f.line}{f.host && <><br />Host: {f.host}</>}</td>
        <td className="num">{f.body} B{f.body > 0 && <><br /><span className="mono small muted">{f.body_hex.slice(0, 11)}…</span></>}</td></tr>)}</tbody></table>
  </Panel>;
}

/* ============================================================== Skill Assessment */
export function AssessmentPage() {
  const { t, tt } = useT();
  const { data: items } = useApi<any[]>("/api/edu/assessment");
  const [ans, setAns] = useState<Record<string, any>>({});
  const [res, setRes] = useState<any>(null);
  const [tab, setTab] = useState<"quiz" | "map">("quiz");
  const { data: prog } = useApi<any>("/api/edu/progress", [res]);
  const areas = Object.entries(prog?.areas ?? {}) as [string, number][];
  return (
    <Page id="assessment">
      <Tabs tabs={[["quiz", t("문제", "Questions"), items?.length], ["map", t("역량 지도", "Competency map")]]} on={tab} set={setTab} />
      {tab === "quiz" && <div className="stack">
        <p className="muted" style={{ margin: 0 }}>{t("서술형은 결과가 아니라 '왜'를 묻습니다. 키워드 루브릭으로 자동 채점하며, 사람의 검토를 권장합니다.", "Written items ask 'why', not 'what'. They are auto-graded with a keyword rubric; human review is recommended.")}</p>
        {(items ?? []).map((q, k) => { const r = res?.items.find((x: any) => x.id === q.id);
          return <Panel key={q.id} style={r ? { boxShadow: `inset 3px 0 0 ${r.score >= .75 ? "var(--ok)" : r.score > 0 ? "var(--warn)" : "var(--danger)"}` } : undefined}>
            <p style={{ marginTop: 0 }}><b>{k + 1}.</b> {tt(q.q)} <span className="chip">{q.area}</span> {q.type !== "mcq" && <span className="chip amber">{t("서술", "written")}</span>}</p>
            {q.type === "mcq" ? <div style={{ display: "grid", gap: 6 }}>{shuffled(q.id, q.options.length).map((j) => [q.options[j], j] as const).map(([o, j]) => <label key={j} className={`opt ${ans[q.id] === j ? "on" : ""}`}>
              <input type="radio" name={q.id} checked={ans[q.id] === j} onChange={() => setAns({ ...ans, [q.id]: j })} /> {tt(o)}</label>)}</div>
              : <textarea className="in" rows={3} style={{ width: "100%" }} value={ans[q.id] ?? ""} onChange={(e) => setAns({ ...ans, [q.id]: e.target.value })} aria-label={`Q${k + 1}`} placeholder={t("자기 말로 설명하세요", "Explain in your own words")} />}
            {r && <div className="learn" style={{ marginTop: 10, marginBottom: 0 }}><Icon name="bulb" /><span><b>{Math.round(r.score * 100)}%</b> — {tt(r.explain)}
              {r.review.length > 0 && <> · {t("복습", "Review")}: {r.review.map((l: string) => <a key={l} href={l.startsWith("c-") ? `#/edu/learn/${l}` : l.startsWith("v-") ? `#/edu/visual/${l}` : `#/edu/practice/${l}`} style={{ marginRight: 6 }}>{l}</a>)}</>}</span></div>}
          </Panel>; })}
        <div className="row"><button className="btn" onClick={async () => { setRes(await api("/api/edu/assessment/grade", { body: { answers: ans } })); setTab("map"); }}><Icon name="check" />{t("채점", "Grade")}</button>
          {res && <span className="muted small">{tt(res.note)}</span>}</div>
      </div>}
      {tab === "map" && <div className="grid2" style={{ alignItems: "start" }}>
        <Lens title={t("영역별 역량", "Competency by area")} sub={t("마지막 평가 기준 · 70% 미만은 주황", "from the latest assessment · amber below 70%")}>
          {areas.length >= 3 ? <Radar areas={areas} /> : areas.length ? areas.map(([a, v]) => <div key={a} style={{ marginBottom: 8 }}><div className="row small" style={{ justifyContent: "space-between" }}><span>{a}</span><span className="mono">{Math.round(v * 100)}%</span></div><div className="meter"><i style={{ width: `${v * 100}%`, background: v < .7 ? "#E07B2E" : "#1F9D55" }} /></div></div>)
            : <Empty mood="think" title={t("아직 평가 기록이 없습니다", "No assessment yet")}>{t("문제 탭에서 한 번 채점하면 지도가 그려집니다.", "Grade once in the Questions tab to draw the map.")}</Empty>}
        </Lens>
        <Panel title={t("약점 기반 추천", "Next, based on weak spots")} icon="bulb">
          {(prog?.recommend ?? []).map((r: any) => <a key={r.id} href={hrefOf(r)} className="row" style={{ padding: "6px 0", textDecoration: "none", color: "inherit", borderBottom: "1px solid var(--border)" }}>
            <Icon name={KIND[r.kind]?.[2] ?? "file"} size={16} /><span style={{ flex: 1 }}>{tt(r.title)}</span><span className="chip">{t(KIND[r.kind]?.[0] ?? r.kind, KIND[r.kind]?.[1] ?? r.kind)}</span></a>)}
          {!prog?.recommend?.length && <p className="muted" style={{ margin: 0 }}>{t("추천할 복습이 없습니다.", "Nothing to review.")}</p>}
        </Panel>
      </div>}
    </Page>
  );
}

/** The right option of every question is stored as the second one: show them in another order, the same at every visit. The answer sent is the stored number. */
function shuffled(id: string, n: number) {
  let h = [...id].reduce((s, c) => (s * 31 + c.charCodeAt(0)) >>> 0, 7);
  const a = Array.from({ length: n }, (_, i) => i);
  for (let i = n - 1; i > 0; i--) { h = (h * 1103515245 + 12345) >>> 0; const j = (h >>> 16) % (i + 1); [a[i], a[j]] = [a[j], a[i]]; }
  return a;
}

function Radar({ areas }: { areas: [string, number][] }) {
  const R = 130, C = 170, n = areas.length;
  const pt = (i: number, v: number) => [C + R * v * Math.sin((2 * Math.PI * i) / n), C - R * v * Math.cos((2 * Math.PI * i) / n)];
  return <svg viewBox="0 0 340 340" width="100%" style={{ maxWidth: 420, display: "block", margin: "auto" }} role="img" aria-label="competency radar">
    {[.25, .5, .75, 1].map((r) => <polygon key={r} points={areas.map((_, i) => pt(i, r).join(",")).join(" ")} fill="none" stroke={r === .75 ? "#3A4B5E" : "#22303F"} strokeDasharray={r === .75 ? "4 3" : undefined} />)}
    {areas.map((_, i) => <line key={i} x1={C} y1={C} x2={pt(i, 1)[0]} y2={pt(i, 1)[1]} stroke="#22303F" />)}
    <polygon points={areas.map(([, v], i) => pt(i, Math.max(.03, v)).join(",")).join(" ")} fill="rgba(242,178,51,.22)" stroke="#F2B233" strokeWidth="2" />
    {areas.map(([a, v], i) => { const [x, y] = pt(i, 1.16); const [px, py] = pt(i, Math.max(.03, v));
      return <g key={a}><circle cx={px} cy={py} r="4" fill={v < .7 ? "#E07B2E" : "#35D0BA"} />
        <text x={x} y={y} fontSize="11.5" fill="#DCE4EC" textAnchor={Math.abs(x - C) < 10 ? "middle" : x > C ? "start" : "end"}>{a} {Math.round(v * 100)}%</text></g>; })}
  </svg>;
}
