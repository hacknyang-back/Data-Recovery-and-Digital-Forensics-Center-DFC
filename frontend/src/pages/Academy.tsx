import { useEffect, useRef, useState } from "react";
import { Cat } from "../brand/Cat";
import { Icon } from "../brand/Icons";
import { api, fmtBytes, Md, useApi, useSt, useT } from "../lib";
import { Empty, hrefOf, Lens, Page, Panel, Sources } from "../ui";
import { HexView, SectorMap } from "../viz";

const no = (n: number) => String(n).padStart(2, "0");
const at = (u: any) => `#/edu/course/${u.id}`;

/* The course decides on the server what is open and what counts (backend/dfc/academy.py). These screens show it. */
export function AcademyPage({ id }: { id?: string }) {
  if (id === "map") return <CourseMap />;
  if (id === "together") return <Together />;
  return id ? <Unit key={id} id={id} /> : <Home />;
}

function Failed({ error, retry }: { error: string; retry: () => void }) {
  const { t } = useT();
  return <Page title={t("루페 아카데미", "Loupe Academy")}><Panel><Empty mood="lost" title={t("과정을 불러오지 못했습니다", "The course could not be loaded")} action={<div className="row"><button className="btn" onClick={retry}><Icon name="refresh" />{t("다시 시도", "Try again")}</button>
    <a className="btn ghost" href="#/edu/practice">{t("자유 실습", "Free practice")}</a><a className="btn ghost" href="#/">{t("분석 도구", "Analysis tools")}</a></div>}>{error}</Empty></Panel></Page>;
}

/** Loupe with the cap of a rank: one to four stripes, and a loupe pinned on after the last stage. Drawn over the picture, which stays as it is. */
export function RankCat({ rank, badge, size = 64 }: { rank: any; badge?: boolean; size?: number }) {
  const { tt } = useT();
  const n = Number(rank.id.slice(1));
  if (localStorage.getItem("dfc.academy.plain") === "1") return <Cat size={size} />;
  return <span className="rankcat" style={{ width: size, height: size }} role="img" aria-label={`${tt(rank)} ${n}`}>
    <Cat size={size} title="" />
    <svg viewBox="0 0 100 100" aria-hidden="true">
      <path d="M22 25 Q24 1 50 1 Q76 1 78 25 Z" fill="#3B4757" stroke="#0F1720" strokeWidth="2" />
      <rect x="15" y="23" width="70" height="7" rx="3.5" fill="#0F1720" />
      {Array.from({ length: n }, (_, i) => <rect key={i} x={50 - n * 5.5 + i * 11 + 2} y="7" width="7" height="14" rx="1.5" fill="#F2B233" />)}
      {badge && <g stroke="#0F1720" strokeWidth="3"><circle cx="78" cy="76" r="14" fill="#F2B233" /><circle cx="78" cy="76" r="7" fill="#fff" /><path d="M87 86l8 9" strokeWidth="7" strokeLinecap="round" /></g>}
    </svg></span>;
}

function Bar({ done, of, label }: { done: number; of: number; label: string }) {
  return <div className="bar" role="progressbar" aria-valuemin={0} aria-valuemax={of} aria-valuenow={done} aria-label={label}><i style={{ width: `${(done / of) * 100}%` }} /></div>;
}

/* ============================================================== first screen */
function Home() {
  const { t, tt } = useT();
  const { data: s, error, reload } = useApi<any>("/api/academy");
  if (error) return <Failed error={error} retry={reload} />;
  if (!s) return <Page title={t("루페 아카데미", "Loupe Academy")}><p className="muted">{t("불러오는 중…", "Loading…")}</p></Page>;
  const n = s.now, progress = `${s.stage.done}/${s.stage.units}`;
  return <Page title={tt(s.title)}>
    <div className="course stack">
      {s.promoted && <Promotion p={s.promoted} />}
      <section className="panel pad stack">
        <div className="row" style={{ gap: 14, flexWrap: "nowrap" }}><RankCat rank={s.rank} badge={s.badge} size={68} />
          <div style={{ flex: 1, minWidth: 0 }}><b>{tt(s.rank)} · {s.finished ? t("수료", "completed") : tt(s.stage.title)}</b>
            {!s.finished && <><div className="muted small" style={{ margin: "2px 0 6px" }}>{t(`이번 단계 ${progress}`, `This stage ${progress}`)}</div><Bar done={s.stage.done} of={s.stage.units} label={t("이번 단계의 진도", "Progress in this stage")} /></>}</div></div>
        {s.before && !s.finished && <p style={{ margin: 0 }} className="muted">{tt(s.before.bridge.learned)} {n && tt(s.before.bridge.next)}</p>}
        {s.before?.rest && n?.state === "open" && <p className="rest"><Icon name="pause" size={16} /> {tt(s.before.rest)}</p>}
        {n && <><h2 className="ask">{tt(n.question)}</h2>
          <div><a className="btn big" href={at(n)}><Icon name="play" />{n.state === "doing" ? t("이어서 확인하기", "Continue") : n.no === 1 ? t("첫 조사 시작", "Start the first investigation") : t(`${no(n.no)} ${tt(n.title)} 시작`, `Start ${no(n.no)} ${tt(n.title)}`)}</a>
            <p className="does">{n.state === "doing" ? t(`${no(n.no)} ${tt(n.title)}의 ‘${t(...STEPS[Math.min(n.step, 5)])}’부터 이어서 엽니다.`, `Opens ${no(n.no)} ${tt(n.title)} at “${t(...STEPS[Math.min(n.step, 5)])}”.`) : tt(n.goal)}</p></div></>}
        {s.waiting && <p style={{ margin: 0 }}><span className="chip outline">{t("준비 중", "being prepared")}</span> {t(`다음 단원(${no(s.waiting.no)} ${tt(s.waiting.title)})은 아직 만들고 있습니다. 끝낸 단원은 언제든 다시 볼 수 있습니다.`, `The next unit, ${no(s.waiting.no)} ${tt(s.waiting.title)}, is still being written. Finished units stay open.`)}</p>}
        {s.finished && <div><a className="btn big" href="#/edu/course/u18"><Icon name="report" />{t("종합 조사 복습", "Go over the full investigation")}</a></div>}
      </section>
      <nav className="row" aria-label={t("다른 길", "Other ways")}><a className="btn ghost" href="#/edu/course/map"><Icon name="map" />{t("내 과정 보기", "My course")}</a>
        <a className="btn ghost" href="#/edu/practice"><Icon name="practice" />{t("자유 실습", "Free practice")}</a><a className="btn ghost" href="#/"><Icon name="bench" />{t("분석 도구", "Analysis tools")}</a><a className="btn ghost" href="#/edu/course/together"><Icon name="eye" />{t("함께 보기", "Look together")}</a></nav>
      <p className="muted small" style={{ margin: 0 }}>{t("기록은 이 기기에 하나만 저장됩니다. 여러 사람이 함께 쓰는 PC에서는 사람마다 나뉘지 않습니다.", "One record is kept on this device. On a shared PC it is not separate for each person.")}</p>
    </div>
  </Page>;
}

/** Shown once for each finished stage, wherever the learner is. */
function Promotion({ p }: { p: any }) {
  const { t, tt } = useT();
  useEffect(() => { api("/api/academy/seen", { body: { stage: p.stage } }).catch(() => {}); }, [p.stage]);
  return <section className="panel pad promo" role="status"><RankCat rank={p.rank} badge={p.badge} size={84} />
    <div style={{ flex: 1, minWidth: 200 }}><span className="chip amber">{t(`${tt(p.title)} 완료`, `${tt(p.title)} completed`)}</span><h2 style={{ fontSize: 19, margin: "6px 0 10px" }}>{tt(p.reward)}</h2>
      {p.next?.ready && <a className="btn" href={at(p.next)}><Icon name="play" />{no(p.next.no)} {tt(p.next.title)}</a>}
      {p.next && !p.next.ready && <p className="muted" style={{ margin: 0 }}>{t(`다음 단원(${no(p.next.no)} ${tt(p.next.title)})은 준비 중입니다.`, `The next unit, ${no(p.next.no)} ${tt(p.next.title)}, is being prepared.`)}</p>}</div></section>;
}

/* ============================================================== map */
const STATE: Record<string, [string, string, string]> = { done: ["완료", "done", "ok"], doing: ["진행 중", "in progress", "amber"], open: ["시작 가능", "open", "amber"], locked: ["잠김", "locked", "outline"], soon: ["준비 중", "being prepared", "outline"] };
function CourseMap() {
  const { t, tt } = useT();
  const { data: m, error, reload } = useApi<any>("/api/academy/map");
  const [plain, setPlain] = useState(localStorage.getItem("dfc.academy.plain") === "1");
  if (error) return <Failed error={error} retry={reload} />;
  if (!m) return <Page title={t("내 과정", "My course")}><p className="muted">{t("불러오는 중…", "Loading…")}</p></Page>;
  const now = m.stages.find((s: any) => s.state === "open")?.id;
  return <Page title={t("내 과정", "My course")} desc={t(`${m.total}단원 가운데 ${m.done}단원을 마쳤습니다.`, `${m.done} of ${m.total} units finished.`)}
    actions={<><button className="btn ghost" aria-pressed={plain} onClick={() => { localStorage.setItem("dfc.academy.plain", plain ? "0" : "1"); setPlain(!plain); }}>{plain ? t("계급 장식 보기", "Show rank caps") : t("계급 장식 숨기기", "Hide rank caps")}</button>
      <a className="btn ghost" href="#/edu/course"><Icon name="back" />{t("오늘 할 것", "Today's step")}</a></>}>
    <div className="course stack">{m.stages.map((s: any) => <details key={s.id} className="panel stage" open={s.id === now}>
      <summary><RankCat key={String(plain)} rank={s.rank} size={40} /><span style={{ flex: 1, minWidth: 0 }}><b>{tt(s.title)} · {tt(s.rank)}</b><br /><span className="small">{tt(s.can)}</span>
        {s.after && <><br /><span className="small muted">{t(`앞 단계의 마지막 단원(${no(s.after.no)} ${tt(s.after.title)}) 뒤에 열립니다.`, `Opens after ${no(s.after.no)} ${tt(s.after.title)}.`)}</span></>}</span>
        <span className={`chip ${s.state === "done" ? "ok" : s.state === "open" ? "amber" : "outline"}`}>{s.state === "locked" && <Icon name="lock" />}{s.done}/{s.units.length}</span></summary>
      {s.parts.map((g: any) => <div key={g.part}>{s.parts.length > 1 && <h3>{tt(g.title)}</h3>}<ul>{s.units.filter((u: any) => u.part === g.part).map((u: any) => { const [ko, en, tone] = STATE[u.state], can = ["done", "doing", "open"].includes(u.state);
        const text = <><span className="mono">{no(u.no)}</span><span style={{ flex: 1, minWidth: 0 }}><b>{tt(u.title)}</b><br /><span className="small muted">{tt(u.goal)}</span></span>{u.practice && <span className="chip real">{t("직접 실습", "hands-on")}</span>}<span className={`chip ${tone}`}>{t(ko, en)}</span></>;
        return <li key={u.id}>{can ? <a href={at(u)}>{text}</a> : <span className="off">{text}</span>}</li>; })}</ul></div>)}
    </details>)}</div>
  </Page>;
}

/* ============================================================== one unit */
const STEPS: [string, string][] = [["먼저 예상하기", "Expect first"], ["눈으로 확인하기", "See it yourself"], ["직접 찾기", "Find it yourself"], ["근거 비교", "Compare"], ["해 보기", "Try it"], ["설명하고 다음으로", "Explain and go on"]];
type Mark = { block: string; field?: string } | null;

function Unit({ id }: { id: string }) {
  const { t, tt } = useT();
  const { data: u, error, reload } = useApi<any>(`/api/academy/units/${id}`);
  if (error) return <Failed error={error} retry={reload} />;
  if (!u) return <Page title={t("단원", "Unit")}><p className="muted">{t("불러오는 중…", "Loading…")}</p></Page>;
  if (u.question) return <Lesson key={id} u={u} reload={reload} />;
  const soon = u.state === "soon", go = u.now ?? u.after;
  return <Page title={`${no(u.unit.no)} ${tt(u.unit.title)}`}><Panel><Empty mood="idle" title={soon ? t("아직 준비 중인 단원입니다", "This unit is still being prepared") : t("아직 열리지 않은 단원입니다", "This unit is not open yet")}
    action={<div className="row" style={{ justifyContent: "center" }}><a className="btn" href={u.now ? at(u.now) : "#/edu/course/map"}><Icon name="play" />{u.now ? t(`${no(u.now.no)} ${tt(u.now.title)} 열기`, `Go to ${no(u.now.no)} ${tt(u.now.title)}`) : t("내 과정 보기", "My course")}</a></div>}>
    {soon ? t("다른 단원과 도구는 그대로 쓸 수 있습니다.", "The other units and all tools can be used.") : go && t(`바로 앞 단원(${no(u.after.no)} ${tt(u.after.title)})의 두 문제를 풀면 열립니다. 분석 도구와 자유 실습은 지금도 쓸 수 있습니다.`, `Opens after the checks of ${no(u.after.no)} ${tt(u.after.title)}. The analysis tools and free practice are open now.`)}</Empty></Panel></Page>;
}

/** Where each unit was left in this visit. Coming back at once, the lesson can be read before its place was saved. */
const left = new Map<string, any>();

function Lesson({ u, reload }: { u: any; reload: () => void }) {
  const { t, tt } = useT();
  const finished = u.checks.every((q: any) => q.passed);
  const was = left.get(u.unit.id) ?? u.place;
  const [step, setStep] = useState<number>(finished ? 5 : Math.min(Math.max(was.step ?? 0, u.place.step ?? 0), 5));
  const [reach, setReach] = useState<number>(finished ? 5 : step);
  const [all, setAll] = useState(false);
  const [guess, setGuess] = useState<string | undefined>(u.place.predict ?? was.predict);
  const [say, setSay] = useState<string>(was.say ?? "");
  const [draft, setDraft] = useState<Record<string, any>>(was.draft ?? {});
  const [mark, setMark] = useState<Mark>(null);
  const [promo, setPromo] = useState<any>(null);
  const [err, setErr] = useState("");
  const box = useRef<HTMLDivElement>(null), first = useRef(true);
  const place = { step: reach, predict: guess, say, draft };
  // what was typed is kept a moment after the last key, and once more when the screen is left
  const latest = useRef(place), dirty = useRef(false); latest.current = place;
  const save = () => { if (!dirty.current) return; dirty.current = false; api(`/api/academy/units/${u.unit.id}/place`, { body: latest.current }).then(() => setErr(""), (e) => { dirty.current = true; setErr(e.message); }); };
  useEffect(() => { if (first.current) { first.current = false; return; } dirty.current = true; left.set(u.unit.id, place); const x = setTimeout(save, 500); return () => clearTimeout(x); }, [reach, guess, say, draft]);
  useEffect(() => save, []);
  // finishing changes the last step after it was opened: bring what is new there into sight
  useEffect(() => { if (promo || (finished && !first.current && step === 5)) box.current?.querySelector(".onward")?.scrollIntoView({ block: "center" }); }, [promo, finished]);
  const go = (n: number) => { setStep(n); setReach((r) => Math.max(r, n)); setTimeout(() => box.current?.querySelector(`[data-step="${n}"]`)?.scrollIntoView({ block: "start", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" })); };
  const show = (m: Mark) => { setMark(m); const n = m?.block === "mistake" || m?.block === "compare" ? 3 : 1; setStep(n); setTimeout(() => box.current?.querySelector(`[data-block="${m?.block}"]`)?.scrollIntoView({ block: "center" })); };
  const next = (n: number, label: string) => step === n && !all && <div style={{ marginTop: 14 }}><button className="btn" onClick={() => go(n + 1)}>{label}<Icon name="chev" /></button></div>;
  const picked = u.predict.options.find((o: any) => o.id === guess);
  const body = [
    <div key={0} className="stack"><p style={{ margin: 0 }}><Inline src={tt(u.predict.q)} /></p>
      <div role="radiogroup" aria-label={t("내 예상", "What I expect")} className="opts">{u.predict.options.map((o: any) => <label key={o.id} className={`opt ${guess === o.id ? "on" : ""}`}><input type="radio" name="predict" checked={guess === o.id} disabled={!!u.place.predict} onChange={() => setGuess(o.id)} />{tt(o)}</label>)}</div>
      <p className="does">{t("맞히는 문제가 아닙니다. 보고 난 뒤 견주려고 적어 둡니다.", "This is not a test. It is kept so that you can compare later.")}</p>{next(0, picked ? t("눈으로 확인하기", "See it yourself") : t("모르겠어요, 확인하러 가기", "Not sure, let me look"))}</div>,
    <div key={1} className="stack">{u.observe.map((b: any) => <Block key={b.id} b={b} mark={mark?.block === b.id ? mark : null} />)}{next(1, t("직접 찾기", "Find it yourself"))}</div>,
    <Tools key={2} u={u} reload={reload} after={next(2, t("근거 비교", "Compare"))} />,
    <div key={3} className="stack"><div data-block="compare" className={mark?.block === "compare" ? "marked" : ""}>
      {picked && <p style={{ margin: "0 0 8px" }}><span className="chip">{t("내 예상", "I expected")}</span> {tt(picked)}</p>}
      <table className="tbl"><thead><tr><th>{t("무엇을", "What")}</th><th>{t("표본에서 읽은 것", "Read in the sample")}</th></tr></thead><tbody>{u.compare.map((r: any, i: number) => <tr key={i}><td>{tt(r)}</td><td><Icon name={r.ok ? "check" : "x"} size={14} className={r.ok ? "ok" : "no"} /> {tt(r.seen)}</td></tr>)}</tbody></table></div>
      <div data-block="mistake" className={`mistake ${mark?.block === "mistake" ? "marked" : ""}`}><b>{t("흔한 실수", "A common mistake")}</b><p><Inline src={tt(u.mistake.wrong)} /></p><p><Inline src={tt(u.mistake.right)} /></p></div>{next(3, t("해 보기", "Try it"))}</div>,
    <div key={4} className="stack">{u.checks.map((q: any, i: number) => <Check key={q.check + q.id} q={q} label={"AB"[i]} unit={u.unit.id} draft={draft[q.id]} setDraft={(v) => setDraft((d) => ({ ...d, [q.id]: v }))} show={show} onDone={(r) => { if (r.promoted) setPromo(r.promoted); reload(); if (r.finished) go(5); }} reload={reload} />)}</div>,
    <div key={5} className="stack"><label className="stack" style={{ gap: 6 }}><span>{tt(u.say)}</span><textarea className="in" rows={2} value={say} onChange={(e) => setSay(e.target.value)} /></label>
      <p className="does">{t("채점하지 않습니다. 이 기기에 저장됩니다.", "Not graded. Kept on this device.")}</p>
      {finished ? <div className="onward"><p style={{ margin: 0 }}><Icon name="check" size={16} className="ok" /> {tt(u.bridge.learned)} <b>{tt(u.bridge.next)}</b></p>
        {promo ? <Promotion p={promo} /> : u.next && (["locked", "soon"].includes(u.next.state) ? <p className="muted" style={{ margin: 0 }}>{t(`다음 단원(${no(u.next.no)} ${tt(u.next.title)})은 준비 중입니다.`, `The next unit, ${no(u.next.no)} ${tt(u.next.title)}, is being prepared.`)}</p>
          : <div><a className="btn" href={at(u.next)}><Icon name="play" />{no(u.next.no)} {tt(u.next.title)}</a></div>)}
        {u.rest && <p className="rest"><Icon name="pause" size={16} /> {tt(u.rest)}</p>}</div>
        : <p className="muted" style={{ margin: 0 }}>{t("‘해 보기’의 두 문제를 풀면 다음 단원이 열립니다.", "Solve both questions under “Try it” to open the next unit.")}</p>}
      <div className="row small">{u.links.map((l: any) => <a key={l.id} href={hrefOf(l)}>{tt(l.title)}</a>)}</div><Sources items={u.sources} /></div>,
  ];
  return <Page title={tt(u.question)} desc={<><span className="chip">{no(u.unit.no)} {tt(u.unit.title)}</span> {finished && <span className="chip ok"><Icon name="check" />{t("완료", "done")}</span>} {u.practice?.done && <span className="chip real">{t("직접 실습 완료", "hands-on practice done")}</span>}</>}
    actions={<>{reach === 5 && <button className="btn ghost" aria-pressed={all} onClick={() => setAll(!all)}>{all ? t("하나씩 보기", "One at a time") : t("모두 펼치기", "Open all")}</button>}<a className="btn ghost" href="#/edu/course"><Icon name="back" />{t("오늘 할 것", "Today's step")}</a></>}>
    <div className="course stack" ref={box}>
      <div className="panel pad intro"><p><b>{t("이번에 할 일", "To do")}</b> {tt(u.task)}</p><p><b>{t("끝나면", "Afterwards")}</b> {tt(u.outcome)}</p><p className="muted"><Inline src={tt(u.why)} /></p></div>
      {STEPS.map((s, i) => { const open = all || i === step, can = i <= reach; return <section key={i} data-step={i} className={`panel step ${open ? "on" : ""}`}>
        <h2><button aria-expanded={open} disabled={!can || all} onClick={() => (open ? undefined : (setStep(i), setMark(null)))}><i>{i < reach || (i === 4 && finished) || (i === 5 && finished) ? "✓" : i + 1}</i>{t(...s)}{!can && <span className="sr">{t("앞을 마치면 열립니다", "opens after the step before")}</span>}</button></h2>
        {open && <div className="in-step">{body[i]}</div>}</section>; })}
      {err && <p className="err small" role="alert">{t("적은 것을 저장하지 못했습니다. 화면에는 그대로 있습니다.", "What you typed could not be saved. It is still on the screen.")} {err}</p>}
    </div>
  </Page>;
}

/** The real tools, on a training case that is only made when the button is pressed. */
function Tools({ u, reload, after }: { u: any; reload: () => void; after: React.ReactNode }) {
  const { t, tt } = useT(), st = useSt();
  const [busy, setBusy] = useState(false), [err, setErr] = useState("");
  const use = (c: any) => { st.setCaseId(c.case_id); st.setEvId(c.evidence_id); st.refresh(); };
  const start = async () => { setBusy(true); setErr(""); try { use(await api(`/api/academy/units/${u.unit.id}/lab`, { method: "POST" })); reload(); } catch (e: any) { setErr(e.message); } setBusy(false); };
  return <div className="stack">
    {!u.lab ? <p className="does">{t("이 단원은 조사 사건으로 이어집니다. 사건을 만들지 않아도, 앞에서 본 ‘미리 확인한 예시’로 단원을 끝낼 수 있습니다.", "This unit leads to an investigation. You can also finish it without one, with the example checked beforehand that you just saw.")}</p>
      : !u.case ? <div><button className="btn ghost" disabled={busy} onClick={start}><Icon name="plus" />{t("훈련 사건 만들기", "Make a training case")}</button>
      <p className="does">{t("합성 이미지로 훈련용 사건을 하나 만듭니다. 만들지 않아도, 앞에서 본 ‘미리 확인한 예시’로 단원을 끝낼 수 있습니다.", "Makes one training case with a synthetic image. You can also finish the unit without it, with the example checked beforehand that you just saw.")}</p></div>
      : <p style={{ margin: 0 }}><span className="chip sim">{t("훈련 사건", "training case")} #{u.case.case_id}</span> {t("아래 도구가 이 사건으로 열립니다.", "The tools below open with this case.")}</p>}
    {err && <p className="err" role="alert">{err}</p>}
    <div className="opts">{u.tools.map((x: any) => { const sim = x.route.startsWith("/edu/"); return <div key={x.route}>{u.case || sim ? <a className="btn ghost" href={`#${x.route}`} onClick={() => !sim && use(u.case)}><Icon name={sim ? "visual" : "bench"} />{tt(x)}</a> : <b>{tt(x)}</b>}<p className="does"><Inline src={tt(x.does)} /></p></div>; })}</div>
    {u.practice && <p className="small muted" style={{ margin: 0 }}>{u.practice.done ? <span className="chip real">{t("직접 실습 완료", "hands-on practice done")}</span> : tt(u.practice)}</p>}
    {after}</div>;
}

/* ============================================================== questions */
function Check({ q, label, unit, draft, setDraft, show, onDone, reload }: { q: any; label: string; unit: string; draft: any; setDraft: (v: any) => void; show: (m: Mark) => void; onDone: (r: any) => void; reload: () => void }) {
  const { t, tt } = useT();
  const [r, setR] = useState<any>(null), [shown, setShown] = useState<any>(null), [busy, setBusy] = useState(false), [err, setErr] = useState("");
  const post = async (what: string, body: any) => { setBusy(true); setErr(""); try { return await api(`/api/academy/units/${unit}/${what}`, { body: { check: q.check, variant: q.id, ...body } }); } catch (e: any) { setErr(e.message); reload(); } finally { setBusy(false); } };
  const set = (v: any) => { setDraft(v); setR(null); };
  const ready = q.type === "choice" ? !!draft : q.type === "multi" ? draft?.length > 0 : q.fields.every((f: any) => draft?.[f.id]?.trim());
  const good = q.passed && !(r && !r.ok);
  return <form className={`panel pad stack check ${good ? "good" : r && !r.ok ? "bad" : ""}`} onSubmit={async (e) => { e.preventDefault(); const x = await post("check", { answer: draft }); if (x) { setR(x); if (x.ok) onDone(x); } }}>
    <p style={{ margin: 0 }}><b>{label}.</b> <Inline src={tt(q.q)} /> {good && <span className="chip ok"><Icon name="check" />{t("해결", "solved")}</span>}</p>
    {q.again && !shown && <p className="small muted" style={{ margin: 0 }}>{t("답을 본 문제 대신 푸는 다른 문제입니다. 이 문제는 답을 보여 주지 않습니다. 틀리면 다시 볼 자리를 알려 줍니다.", "Another question instead of the one whose answer you saw. Its answer is not shown; after a wrong answer you are told where to look.")}</p>}
    {q.material && <Block b={{ type: q.material.as ?? "hex", ...q.material, id: q.material.block }} mark={r?.mark?.block === q.material.block ? r.mark : null} />}
    {q.options && <div role={q.type === "multi" ? "group" : "radiogroup"} aria-label={label} className="opts">{q.options.map((o: any) => { const on = q.type === "multi" ? !!draft?.includes(o.id) : draft === o.id;
      return <label key={o.id} className={`opt ${on ? "on" : ""}`}><input type={q.type === "multi" ? "checkbox" : "radio"} name={q.id} checked={on} onChange={() => set(q.type !== "multi" ? o.id : on ? draft.filter((x: string) => x !== o.id) : [...(draft ?? []), o.id])} />{tt(o)}</label>; })}</div>}
    {q.fields && <><div className="nums">{q.fields.map((f: any) => { const p = r?.parts?.[f.id]; return <label key={f.id}><span>{tt(f)}</span><span className="row" style={{ flexWrap: "nowrap" }}><input className="in mono" inputMode="text" autoComplete="off" value={draft?.[f.id] ?? ""} aria-invalid={p ? !p.ok : undefined} onChange={(e) => set({ ...draft, [f.id]: e.target.value })} />{tt(f.unit)}{p?.ok && <Icon name="check" size={16} className="ok" />}</span>
      {p?.say && <span className="small err"><Inline src={tt(p.say)} /></span>}</label>; })}</div><p className="does">{t("십진수(1048576, 1,048,576)나 16진수(0x100000)로 적습니다.", "Decimal (1048576, 1,048,576) or hexadecimal (0x100000).")}</p></>}
    <div className="row"><button className="btn" disabled={!ready || busy}>{t("확인하기", "Check")}</button>
      {r && !r.ok && !q.passed && !q.last && <button type="button" className="btn ghost" disabled={busy} title={t("답을 보면 다른 문제로 바뀝니다", "After that you get another question")} onClick={async () => { const x = await post("reveal", {}); if (x) setShown(x); }}>{t("답 보기", "Show the answer")}</button>}</div>
    <div aria-live="polite" className="stack" style={{ gap: 8 }}>
      {r && !r.ok && !shown && <p style={{ margin: 0 }}><Icon name="search" size={15} /> <Inline src={tt(r.look)} /> {r.mark && r.mark.block !== q.material?.block && <button type="button" className="btn ghost small" onClick={() => show(r.mark)}>{t("그 자리 보기", "Show me the place")}</button>}</p>}
      {(good || r?.ok) && (r?.explain ?? q.explain) && <p style={{ margin: 0 }}><Icon name="check" size={15} className="ok" /> <Inline src={tt(r?.explain ?? q.explain)} /></p>}
      {shown && <div><p style={{ margin: "0 0 6px" }}><b>{t("답", "Answer")}</b>: {shown.answer.map(tt).join(" / ")}</p><p style={{ margin: "0 0 8px" }}><Inline src={tt(shown.explain)} /></p>
        <button type="button" className="btn" onClick={reload}>{t("다른 문제로 다시 확인", "Check again with another question")}</button></div>}
      {err && <p className="err" role="alert" style={{ margin: 0 }}>{err}</p>}</div>
  </form>;
}

const Inline = ({ src }: { src: string }) => <>{src.split(/(`[^`]+`|\*\*[^*]+\*\*)/).map((x, i) => (x.startsWith("`") ? <code key={i}>{x.slice(1, -1)}</code> : x.startsWith("**") ? <b key={i}>{x.slice(2, -2)}</b> : x))}</>;

/* ============================================================== blocks a lesson is made of */
function Block({ b, mark }: { b: any; mark: Mark }) {
  const { t, tt } = useT();
  const cls = mark ? "marked" : "";
  if (b.type === "text") return <div data-block={b.id} className={cls}><Md src={tt(b.body)} /></div>;
  if (b.type === "more") return <details data-block={b.id} className={cls}><summary>{tt(b.title)}</summary><Md src={tt(b.body)} /></details>;
  if (b.type === "lines") return <div data-block={b.id} className={`stack ${cls}`} style={{ gap: 8 }}>{b.rows.map((r: any, i: number) => <div key={i} className="line"><span className={`chip ${i ? "real" : ""}`}>{tt(r.tag)}</span><span>{tt(r)}</span></div>)}</div>;
  const V = ({ hex: HexBlock, tabs: TabsBlock, copies: Copies, sums: Sums, address: Address, table: TableBlock, cells: Cells, map: MapBlock } as Record<string, any>)[b.type];
  return <div data-block={b.id} className={cls}><Lens title={tt(b.title)} right={!b.written && <span className="chip">{t("미리 확인한 예시", "checked beforehand")}</span>}>{b.does && <p className="does"><Inline src={tt(b.does)} /></p>}<V b={b} mark={mark} /></Lens>
    {b.note && <div className="note"><Md src={tt(b.note)} /></div>}</div>;
}

/** Bytes with the names of their fields. Every field is a button, so it works with the keyboard as well. */
function HexBlock({ b, mark }: { b: any; mark: Mark }) {
  const { t, tt } = useT();
  const fields: any[] = b.data.fields ?? [];
  const find = (id?: string) => fields.find((f) => f.id === id) ?? null;
  const [sel, setSel] = useState<any>(find(mark?.field ?? b.focus)), [hover, setHover] = useState<any>(null);
  useEffect(() => { if (mark?.field) setSel(find(mark.field)); }, [mark?.field]);
  const on = hover ?? sel;
  return <><HexView hex={b.data.hex} offset={b.data.offset} fields={fields} hover={on} setHover={setHover} changed={b.data.changed && new Set<number>(b.data.changed)} />
    {b.data.changed && <p className="read small">{t("빨간 칸이 바뀐 바이트입니다.", "The red bytes are the ones that changed.")} {b.data.changed.length}{t("개", "")}</p>}
    {fields.length > 0 && <><div className="fields" role="group" aria-label={t("칸", "Fields")}>{fields.map((f) => <button type="button" key={f.id} className={`chip ${on === f ? "on" : ""}`} aria-pressed={sel === f} onClick={() => setSel(f)}>{tt(f.name)}</button>)}</div>
      <p className="read" aria-live="polite">{on ? <><b>{tt(on.name)}</b> <span className="mono">{on.value === "" ? "—" : typeof on.value === "number" ? on.value.toLocaleString("en-US") : on.value}</span> <span className="muted">{t(`${on.offset.toLocaleString("en-US")}번째 바이트부터 ${on.size}바이트`, `${on.size} bytes from byte ${on.offset.toLocaleString("en-US")}`)}</span></> : <span className="muted">{t("칸을 하나 눌러 보세요.", "Press a field.")}</span>}</p></>}</>;
}

const VIEW: Record<string, any> = {};
function TabsBlock({ b }: { b: any }) {
  const { tt } = useT();
  const [i, setI] = useState(0), V = VIEW[b.tabs[i].type ?? "hex"];
  return <><div className="fields" role="tablist">{b.tabs.map((x: any, k: number) => <button type="button" role="tab" key={k} aria-selected={i === k} className={`chip ${i === k ? "on" : ""}`} onClick={() => setI(k)}>{tt(x.title)}</button>)}</div>
    <div key={i} className="tabbed"><V b={b.tabs[i]} mark={null} />{b.tabs[i].note && <div className="note"><Md src={tt(b.tabs[i].note)} /></div>}</div></>;
}

/** Rows that were read, one under the other. Which columns are shown is said in the lesson. */
function TableBlock({ b, mark }: { b: any; mark: Mark }) {
  const { tt } = useT();
  const cell = (v: any) => (v == null || v === "" ? "—" : typeof v === "number" ? v.toLocaleString("en-US") : tt(v));
  return <div className="scroll"><table className={`tbl lined ${b.cols.length > 3 ? "many" : ""}`}><thead><tr>{b.cols.map((c: any) => <th key={c.key} className={c.num ? "num" : ""}>{tt(c)}</th>)}</tr></thead>
    <tbody>{b.data.map((r: any, i: number) => <tr key={i} className={mark?.field != null && String(r.id ?? r.n ?? r.name) === String(mark.field) ? "sel" : ""}>{b.cols.map((c: any) => <td key={c.key} data-h={tt(c)} className={`${c.mono ? "mono" : ""} ${c.num ? "num" : ""}`}>{cell(r[c.key])}</td>)}</tr>)}</tbody></table></div>;
}

/** Clusters in the order of the disk. A letter says what the colour says; the same is written below as ranges. */
function Cells({ b }: { b: any }) {
  const { t, tt } = useT();
  const kind = Object.fromEntries(b.legend.map((x: any) => [x.s, x]));
  const runs: any[] = [];
  for (const c of b.data) { const r = runs[runs.length - 1]; if (r?.s === c.s) r.to = c.n; else runs.push({ s: c.s, from: c.n, to: c.n }); }
  return <><div className="cells" aria-hidden="true">{b.data.map((c: any) => <span key={c.n} className={`c-${kind[c.s].tone}`} title={`${c.n} ${tt(kind[c.s])}`}><b>{c.n}</b><i>{kind[c.s].mark}</i></span>)}</div>
    <div className="row small" style={{ marginTop: 8, gap: 14 }}>{b.legend.map((x: any) => <span key={x.s} className="key"><span className={`cell c-${x.tone}`}><i>{x.mark}</i></span>{tt(x)}</span>)}</div>
    <p className="read small">{runs.map((r) => `${r.from}${r.to > r.from ? `–${r.to}` : ""} ${tt(kind[r.s])}`).join(" · ")} <span className="muted">({t("클러스터 번호", "cluster numbers")})</span></p></>;
}

function MapBlock({ b }: { b: any }) {
  return <SectorMap map={b.data} size={b.data[b.data.length - 1][1]} />;
}
/** The way from a name to its content, one box for each record on the way. A cut is a word and a mark, not only a colour. */
function Chain({ b }: { b: any }) {
  const { t, tt } = useT();
  return <div className="chains">{b.rows.map((r: any) => <div key={r.name}><b className="mono">{r.name}</b><ol>{r.links.map((x: any, i: number) => <li key={i} className={x.cut ? "cut" : ""}><small>{tt(x.k)}</small><span>{x.cut && <b>✕ {t("끊김", "cut")} </b>}{tt(x.v)}</span></li>)}</ol></div>)}</div>;
}
Object.assign(VIEW, { chain: Chain,  hex: HexBlock, table: TableBlock, cells: Cells, map: MapBlock });

/* ============================================================== looking together */
/** For a class: what was read in the samples, for every unit, whatever the learner's own progress. No lesson, no questions, nothing counts. */
function Together() {
  const { t, tt } = useT();
  const [id, setId] = useState<string | null>(null);
  const { data: list, error, reload } = useApi<any>("/api/academy/together");
  const { data: x } = useApi<any>(id ? `/api/academy/together?unit=${id}` : null);
  if (error) return <Failed error={error} retry={reload} />;
  const show = x?.unit.id === id ? x : null;
  return <Page title={t("함께 보기", "Look together")} desc={t("수업에서 같은 화면을 함께 볼 때 씁니다. 표본에서 읽은 값만 있고, 설명과 문제는 각 단원에 있습니다. 진도는 바뀌지 않습니다.", "For looking at the same thing in class. Only the values read from the samples are here; explanations and questions are in the units. Your progress does not change.")}
    actions={<a className="btn ghost" href="#/edu/course"><Icon name="back" />{t("오늘 할 것", "Today's step")}</a>}>
    <div className="course stack"><label className="row"><span>{t("단원", "Unit")}</span><select className="in" style={{ flex: 1, minWidth: 0 }} value={id ?? ""} onChange={(e) => setId(e.target.value || null)}><option value="">{t("고르세요", "Choose one")}</option>
      {(list?.units ?? []).map((u: any) => <option key={u.id} value={u.id}>{no(u.no)} {tt(u.title)}</option>)}</select></label>
      {show && <><h2 className="ask">{tt(show.question)}</h2>{show.blocks.map((b: any) => <Block key={id + b.id} b={b} mark={null} />)}
        <p className="small muted" style={{ margin: 0 }}>{t("도구에서 직접 보려면 자유 실습으로 사건을 만든 뒤 여세요", "To look with the tools, make a case in free practice first")}: {show.tools.map((x: any) => tt(x)).join(", ")}. <a href="#/edu/practice">{t("자유 실습", "Free practice")}</a></p></>}</div>
  </Page>;
}

/** Three copies of one file next to the hash that was written down when it was received. */
function Copies({ b }: { b: any }) {
  const { t } = useT();
  const d = b.data, [i, setI] = useState<number | null>(null), c = i === null ? null : d.copies[i];
  return <><p className="sum"><span>{t("받을 때 적은 값", "Written down on receipt")} · {d.size.toLocaleString("en-US")} {t("바이트", "bytes")}</span><span className="mono">{d.sha256}</span></p>
    <div className="fields" role="group">{d.copies.map((x: any, k: number) => <button type="button" key={k} className={`chip ${i === k ? "on" : ""}`} aria-pressed={i === k} onClick={() => setI(k)}>{x.name}</button>)}</div>
    {c && <div aria-live="polite"><p className="sum"><span>{c.name} · {c.size.toLocaleString("en-US")} {t("바이트", "bytes")} <b className={c.sha256 === d.sha256 ? "same" : "diff"}>{c.sha256 === d.sha256 ? t("같음", "same") : t("다름", "different")}</b></span><span className="mono">{c.sha256}</span></p>
      <HexView hex={c.hex} offset={d.row} changed={new Set(c.changed)} />
      <p className="read">{c.changed.length ? t(`${d.at}번째 바이트: ${d.before}(${d.before_bits}) → ${d.after}(${d.after_bits}). 1비트가 다릅니다.`, `Byte ${d.at}: ${d.before} (${d.before_bits}) → ${d.after} (${d.after_bits}). One bit differs.`) : c.size !== d.size ? t("보이는 부분은 같지만 끝의 1바이트가 없습니다.", "This part is the same, but the last byte is missing.") : t("모든 바이트가 같습니다. 다른 것은 파일 이름뿐입니다.", "Every byte is the same. Only the file name differs.")}</p></div>}</>;
}

function Sums({ b, mark }: { b: any; mark: Mark }) {
  const { t } = useT();
  const d = b.data, row = (name: string, x: any, on = false) => <p key={name} className={`sum ${on ? "marked" : ""}`}><span>{name} · {x.size.toLocaleString("en-US")} {t("바이트", "bytes")}</span><span className="mono">{x.sha256}</span></p>;
  return <>{row(t("받을 때 적은 값", "Written down on receipt"), d)}{[...d.copies].sort((x: any, y: any) => x.name.localeCompare(y.name)).map((x: any) => row(x.name, x))}{mark && <p className="read">{t(`받을 때 적은 값은 ${d.sha256.slice(0, 8)}로 시작하고 ${d.sha256.slice(-8)}로 끝납니다.`, `The value from receipt starts with ${d.sha256.slice(0, 8)} and ends with ${d.sha256.slice(-8)}.`)}</p>}</>;
}

function Address({ b }: { b: any }) {
  const { t, tt } = useT();
  const [i, setI] = useState(b.start ?? 0), s = b.data[i];
  return <><div className="strip" role="group" aria-label="LBA">{b.data.map((x: any, k: number) => <button type="button" key={k} className={i === k ? "on" : ""} aria-pressed={i === k} onClick={() => setI(k)}><b className="mono">{x.lba.toLocaleString("en-US")}</b><small>{tt(b.names[k])}</small></button>)}</div>
    <p className="read" aria-live="polite" style={{ fontSize: 15 }}><span className="mono">{s.lba.toLocaleString("en-US")} × 512 = <b>{s.offset.toLocaleString("en-US")}</b></span> {t("바이트", "bytes")} <span className="muted mono">(0x{s.offset.toString(16).toUpperCase()}{s.offset >= 1048576 && `, ${fmtBytes(s.offset)}`})</span></p>
    <HexView hex={s.hex} offset={s.offset} /></>;
}
