import { Component, lazy, Suspense, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { AREAS, GROUPS, area, areaHref } from "./areas";
import { Cat } from "./brand/Cat";
import { Icon } from "./brand/Icons";
import { LOOKS } from "./look";
import { fmtBytes, fmtDur, JOB_NAMES, jobAction, jobState, trainingOf, useApi, useCase, useHash, useJob, usePlatform, useSt, useT } from "./lib";
import Bench from "./pages/Bench";

/** A screen is fetched when it is first opened. The workbench is the start page and comes with the program. */
const page = <M,>(load: () => Promise<M>, name: keyof M) => lazy(async () => ({ default: (await load())[name] as React.ComponentType<any> }));
const cases = () => import("./pages/CaseViews"), recovery = () => import("./pages/Recovery"), analysis = () => import("./pages/Analysis"), artifacts = () => import("./pages/Artifacts"), edu = () => import("./pages/Edu");
const PRO: Record<string, any> = { disk: page(recovery, "DiskPage"), deleted: page(recovery, "DeletedPage"), partition: page(recovery, "PartitionPage"), carving: page(recovery, "CarvingPage"), media: page(recovery, "MediaPage"),
  imaging: page(recovery, "ImagingPage"), hex: page(recovery, "HexPage"), network: page(analysis, "NetworkPage"), timeline: page(analysis, "TimelinePage"), evidence: page(cases, "EvidencePage"), reports: page(cases, "ReportsPage"), case: page(cases, "CasePage"),
  memory: page(artifacts, "MemoryPage"), windows: page(artifacts, "WindowsPage"), linux: page(artifacts, "LinuxPage"), metadata: page(artifacts, "MetadataPage") };
const EDU: Record<string, any> = { course: page(() => import("./pages/Academy"), "AcademyPage"), learn: page(edu, "LearnPage"), easy: page(edu, "EasyPage"), visual: page(() => import("./pages/Visual"), "default"), practice: page(edu, "PracticePage"),
  investigation: page(edu, "InvestigationPage"), assessment: page(edu, "AssessmentPage") };
const CasesPage = page(cases, "CasesPage"), EnginesPage = page(() => import("./pages/Engines"), "default");

/** A screen that cannot be loaded or shown says so in its own place: the menu and every other screen stay. */
class Guard extends Component<{ text: [string, string, string]; children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() {
    const [title, hint, again] = this.props.text;
    return !this.state.failed ? this.props.children : <div className="page"><div className="empty" role="alert"><Cat mood="lost" /><b>{title}</b><p>{hint}</p>
      <button className="btn" onClick={() => location.reload()}><Icon name="refresh" />{again}</button></div></div>;
  }
}

function routeId(parts: string[]) {
  if (parts[0] === "pro" || parts[0] === "edu") return parts[1];
  if (parts[0] === "cases") return "cases";
  if (parts[0] === "engines") return "engines";
  return "bench";
}

export default function App() {
  const h = useHash();
  const st = useSt();
  const { t, lang } = useT();
  const { win, edition, version } = usePlatform();
  const [pal, setPal] = useState(false);
  const [nav, setNav] = useState(false);
  useEffect(() => {
    const f = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setPal((p) => !p); }
      if (e.key === "/" && !/INPUT|TEXTAREA|SELECT/.test((e.target as HTMLElement).tagName)) { e.preventDefault(); setPal(true); }
    };
    addEventListener("keydown", f); return () => removeEventListener("keydown", f);
  }, []);
  useEffect(() => { setNav(false); document.querySelector("main")?.scrollTo(0, 0); }, [h]);
  const parts = h.split("/").filter(Boolean);
  const id = routeId(parts);
  const cur = area(id);
  const screen = (() => {
    if (parts[0] === "pro" && PRO[parts[1]]) { const P = PRO[parts[1]]; return <P key={parts[1]} />; }
    if (parts[0] === "edu" && EDU[parts[1]]) { const P = EDU[parts[1]]; return <P key={h} id={parts[2]} />; }
    if (parts[0] === "cases") return <CasesPage />;
    if (parts[0] === "engines") return <EnginesPage />;
    return <Bench />;
  })();
  const group = GROUPS.find((g) => g[0] === cur?.group);
  return (
    <div className="shell">
      <aside className={`side ${nav ? "open" : ""}`} aria-label={t("주 메뉴", "Main menu")}>
        <a className="brand" href="#/"><Cat /><span><b>HackNyang <em>DFC</em>{win && <i className="win" title={edition ?? undefined}>WIN</i>}</b><small>Data Recovery &amp; Digital Forensics Center</small></span></a>
        <div className="tiles">
          <a className={`tile wide ${id === "course" ? "on" : ""}`} href="#/edu/course"><Icon name="flag" /><b>{t("루페 아카데미", "Loupe Academy")}</b><small>{t("처음부터 차례로 배우기", "Learn step by step")}</small></a>
          <a className={`tile ${id === "easy" ? "on" : ""}`} href="#/edu/easy"><Icon name="easy" /><b>Easy Center</b><small>{t("루페와 함께 복구", "Recover with Loupe")}</small></a>
          <a className={`tile ${id === "learn" ? "on" : ""}`} href="#/edu/learn"><Icon name="learn" /><b>Learning</b><small>{t("원리와 개념", "How it works")}</small></a>
        </div>
        <nav>
          {GROUPS.map(([g, ko, en]) => <div key={g}>
            <h4>{lang === "ko" ? ko : en}</h4>
            {AREAS.filter((a) => a.group === g && !(g === "edu" && ["course", "easy", "learn"].includes(a.id))).map((a) =>
              <a key={a.id} href={areaHref(a)} className={id === a.id ? "on" : ""} aria-current={id === a.id ? "page" : undefined}>
                <Icon name={a.icon} />{lang === "ko" ? a.ko : a.en}
                {a.status === "impl" && <span className="st" title={t("구현됨 · 일부 미검증", "implemented · partly unverified")}>{t("구현", "impl")}</span>}
                {a.status === "sim" && <span className="st sim">{t("시뮬", "sim")}</span>}
              </a>)}
          </div>)}
        </nav>
        <div className="foot"><span>{version && `v${version}`}</span>
          <Looks />
          <span>by HackNyang</span></div>
      </aside>
      {nav && <div className="overlay" style={{ zIndex: 55, background: "rgba(5,9,14,.4)" }} onClick={() => setNav(false)} />}
      <header className="top">
        <button className="iconbtn menu" aria-label={t("메뉴", "Menu")} onClick={() => setNav(true)}><Icon name="menu" /></button>
        <div className="crumb">{group && <span>{lang === "ko" ? group[1] : group[2]}</span>}{group && <Icon name="chev" size={13} />}<b>{cur ? (lang === "ko" ? cur.ko : cur.en) : ""}</b></div>
        <span className="spacer" />
        {parts[0] !== "edu" && <BackToUnit />}
        <Context />
        <span className="seal" title={t("DFC는 증거를 읽기 전용으로만 엽니다. 결과는 사건 폴더에만 저장되며 원본 장치에는 쓰지 않습니다.", "DFC opens evidence read-only. Results go to the case folder, never to the source device.")}>
          <Icon name="lock" /><span className="lbl">{t("읽기 전용 · 원본 보호", "Read-only · evidence protected")}</span></span>
        <button className="search-btn" onClick={() => setPal(true)} aria-label={t("기능·개념 검색", "Search features and concepts")}><Icon name="search" /><span className="lbl">{t("이동·검색", "Go to")}</span><span className="spacer" /><span className="kbd">Ctrl K</span></button>
        <button className={`iconbtn ${st.learn ? "on" : ""}`} onClick={() => st.setLearn(!st.learn)} aria-pressed={st.learn} title={t("Learn Mode: 화면마다 원리 설명 보기", "Learn Mode: explanations on every screen")}><Icon name="bulb" /></button>
        <div className="seg" role="radiogroup" aria-label="language"><button className={lang === "ko" ? "on" : ""} onClick={() => st.setLang("ko")}>한</button><button className={lang === "en" ? "on" : ""} onClick={() => st.setLang("en")}>EN</button></div>
        <button className="iconbtn" onClick={() => st.setTheme(st.theme === "dark" ? "light" : "dark")} aria-label={t("테마 전환", "Toggle theme")}><Icon name={st.theme === "dark" ? "sun" : "moon"} /></button>
      </header>
      <main id="main"><Guard key={parts.slice(0, 2).join("/")} text={[t("이 화면을 불러오지 못했습니다", "This screen could not be loaded"), t("다른 화면은 그대로 쓸 수 있습니다.", "All other screens still work."), t("다시 불러오기", "Load again")]}>
        <Suspense fallback={<p className="page muted">{t("불러오는 중…", "Loading…")}</p>}>{screen}</Suspense></Guard></main>
      <Dock />
      {pal && <Palette close={() => setPal(false)} />}
    </div>
  );
}

/** Choice of the four looks. It stays open while they are tried, and says so when one cannot be loaded. */
function Looks() {
  const st = useSt();
  const { t } = useT();
  const [open, setOpen] = useState(false);
  const [failed, setFailed] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const now = LOOKS.findIndex((l) => l.id === st.design);
  const close = () => { setOpen(false); box.current?.querySelector("button")?.focus(); };
  useEffect(() => {
    if (!open) return;
    setFailed(false);
    box.current?.querySelector<HTMLElement>("[aria-checked=true]")?.focus();
    const f = (e: MouseEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    addEventListener("mousedown", f); return () => removeEventListener("mousedown", f);
  }, [open]);
  const pick = async (i: number) => { setFailed(false); if ((await st.setDesign(LOOKS[i].id)) === false) setFailed(true); };
  const keys = (e: React.KeyboardEvent) => {
    if (e.key === "Escape") { e.stopPropagation(); close(); }
    if (!(e.target as HTMLElement).closest(".looks-pop")) return;
    const step = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[e.key];
    if (!step) return;
    e.preventDefault();
    const all = [...box.current!.querySelectorAll<HTMLElement>("[role=radio]")], i = (all.indexOf(document.activeElement as HTMLElement) + step + all.length) % all.length;
    all[i].focus(); pick(i);
  };
  const left = (e: React.FocusEvent) => { if (e.relatedTarget && !box.current?.contains(e.relatedTarget as Node)) setOpen(false); };
  return <div className="looks" ref={box} onBlur={left} onKeyDown={open ? keys : undefined}>
    <button className="looks-btn" aria-haspopup="dialog" aria-expanded={open} aria-label={`${t("디자인", "Design")}: ${t(...LOOKS[now].name)}`} onClick={() => setOpen(!open)}>
      <Icon name="layers" size={14} />{t(...LOOKS[now].name)}</button>
    {open && <div className="looks-pop" role="dialog" aria-label={t("디자인 고르기", "Choose a design")}>
      <div role="radiogroup" aria-label={t("디자인", "Design")}>{LOOKS.map((l, i) =>
        <button key={l.id} role="radio" aria-checked={i === now} aria-label={t(...l.name)} aria-describedby={`look-${l.id}`} tabIndex={i === now ? 0 : -1} onClick={() => pick(i)}>
          <i className={`thumb ${l.id}`} aria-hidden="true"><i /><i /><i /></i><span><b>{t(...l.name)}</b><small id={`look-${l.id}`}>{t(...l.note)}</small></span></button>)}</div>
      {failed && <p className="err small" role="alert">{t("디자인 파일을 불러오지 못해 지금 모습을 그대로 둡니다.", "The file of this design could not be loaded. The page stays as it is.")}</p>}
    </div>}
  </div>;
}

/** From a tool back to the lesson it was opened for. Only a training case of the academy has it; a real case never does. */
function BackToUnit() {
  const { t } = useT();
  const unit = trainingOf(useCase("context").c)?.academy;
  if (!/^u\d+$/.test(unit ?? "")) return null;
  return <a className="chip amber" href={`#/edu/course/${unit}`} style={{ textDecoration: "none" }}><Icon name="back" />{t(`${unit.slice(1)}단원으로`, `Unit ${unit.slice(1)}`)}</a>;
}

/** Case / evidence switcher: the one place that sets what every screen works on. */
function Context() {
  const st = useSt();
  const { t } = useT();
  const [open, setOpen] = useState(false);
  const { c, ev } = useCase("context");
  const { data: cases } = useApi<any[]>(open ? "/api/cases" : null, [open]);
  const [peek, setPeek] = useState<number | null>(null);
  const { data: pc } = useApi<any>(open && (peek ?? st.caseId) ? `/api/cases/${peek ?? st.caseId}/context` : null, [open, peek]);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const f = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false); };
    const k = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    addEventListener("mousedown", f); addEventListener("keydown", k);
    return () => { removeEventListener("mousedown", f); removeEventListener("keydown", k); };
  }, [open]);
  return <div ref={ref} className="ctx-wrap" style={{ position: "relative", minWidth: 0 }}>
    <button className="ctx" onClick={() => { setPeek(null); setOpen(!open); }} aria-expanded={open} aria-haspopup="dialog">
      <Icon name={ev ? "disk" : "cases"} />
      <span className="ev"><small>{c ? `#${c.id} ${c.name}` : t("사건 없음", "No case")}{c?.kind === "training" ? ` · ${t("교육", "training")}` : ""}</small>
        <b>{ev ? `${ev.label}` : t("증거를 고르세요", "Pick evidence")}</b></span>
      {ev && <span className={`chip ${c?.kind === "training" ? "sim" : "real"}`}>{c?.kind === "training" ? t("실습", "lab") : t("실제", "real")}</span>}
      <Icon name="down" />
    </button>
    {open && <div className="ctx-pop" role="dialog" aria-label={t("사건과 증거 선택", "Choose case and evidence")} style={{ right: 0 }}>
      <div className="col"><h5>{t("사건", "Cases")}</h5>
        {(cases ?? []).map((x) => <button key={x.id} className={`item ${(peek ?? st.caseId) === x.id ? "on" : ""}`} onClick={() => setPeek(x.id)}>
          <Icon name="cases" size={16} /><span style={{ flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>#{x.id} {x.name}</span>
          {x.kind === "training" && <span className="chip sim">{t("교육", "edu")}</span>}</button>)}
        <a className="btn ghost small" style={{ margin: 8 }} href="#/cases" onClick={() => setOpen(false)}><Icon name="plus" />{t("새 사건", "New case")}</a>
      </div>
      <div className="col"><h5>{t("증거", "Evidence")}</h5>
        {(pc?.evidence ?? []).map((e: any) => <button key={e.id} className={`item ${st.evId === e.id && st.caseId === pc.id ? "on" : ""}`}
          onClick={() => { st.setCaseId(pc.id); st.setEvId(e.id); setOpen(false); }}>
          <Icon name={e.kind === "pcap" ? "network" : e.kind === "memory" ? "memory" : ["evtx", "registry", "lnk", "prefetch"].includes(e.kind) ? "windows" : "disk"} size={16} />
          <span style={{ flex: 1, minWidth: 0 }}><span style={{ display: "block", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{e.label}</span>
            <small className="muted">{e.kind} · {fmtBytes(e.size)}{e.verify_ok ? " · ✓" : ""}</small></span></button>)}
        {pc && !pc.evidence.length && <p className="muted small" style={{ padding: 8 }}>{t("증거가 없습니다. 사건 작업공간에서 등록하세요.", "No evidence yet. Add it in the Case Workspace.")}</p>}
        {pc && <button className="item" onClick={() => { st.setCaseId(pc.id); st.setEvId(null); setOpen(false); location.hash = "/pro/case"; }}><Icon name="workspace" size={16} />{t("이 사건의 작업공간 열기", "Open this case's workspace")}</button>}
      </div>
    </div>}
  </div>;
}

function Palette({ close }: { close: () => void }) {
  const { t, tt, lang } = useT();
  const [q, setQ] = useState("");
  const [i, setI] = useState(0);
  const { data: concepts } = useApi<any[]>("/api/edu/content?kind=concepts");
  const { data: practice } = useApi<any[]>("/api/edu/content?kind=practice");
  const items = useMemo(() => [
    ...AREAS.map((a) => ({ label: lang === "ko" ? a.ko : a.en, sub: lang === "ko" ? a.dko : a.den, href: areaHref(a), icon: a.icon })),
    ...(concepts ?? []).map((c) => ({ label: tt(c.title), sub: t("개념", "Concept"), href: `#/edu/learn/${c.id}`, icon: "learn" })),
    ...(practice ?? []).map((c) => ({ label: tt(c.title), sub: t("실습", "Practice"), href: `#/edu/practice/${c.id}`, icon: "practice" })),
  ].filter((x) => (x.label + x.sub).toLowerCase().includes(q.toLowerCase())), [q, concepts, practice, lang]);
  const go = (href: string) => { location.hash = href.slice(1); close(); };
  return <div className="overlay" onClick={close}>
    <div className="palette" onClick={(e) => e.stopPropagation()} role="dialog" aria-label={t("명령 팔레트", "Command palette")}>
      <input autoFocus placeholder={t("기능, 개념, 실습 검색 · ↑↓ 이동 · Enter 열기 · Esc 닫기", "Search features, concepts, labs · ↑↓ · Enter · Esc")} value={q}
        onChange={(e) => { setQ(e.target.value); setI(0); }}
        onKeyDown={(e) => {
          if (e.key === "Escape") close();
          if (e.key === "ArrowDown") { e.preventDefault(); setI(Math.min(i + 1, items.length - 1)); }
          if (e.key === "ArrowUp") { e.preventDefault(); setI(Math.max(i - 1, 0)); }
          if (e.key === "Enter" && items[i]) go(items[i].href);
        }} />
      <div className="list">{items.slice(0, 50).map((x, k) => <a key={x.href} href={x.href} className={k === i ? "on" : ""} onClick={close} onMouseEnter={() => setI(k)}>
        <Icon name={x.icon} />{x.label}<small>{x.sub}</small></a>)}
        {!items.length && <p className="muted" style={{ padding: 12 }}>{t("일치하는 항목이 없습니다.", "Nothing matches.")}</p>}</div>
    </div>
  </div>;
}

/** Job dock: every tracked job with progress, ETA, stop/resume, and a result link — wherever you are. */
function Dock() {
  const st = useSt();
  if (!st.tracked.length) return null;
  return <div className="dock" aria-live="polite">{st.tracked.map((id) => <DockCard key={id} id={id} />)}</div>;
}

function DockCard({ id }: { id: number }) {
  const { t } = useT();
  const st = useSt();
  const job = useJob(id, false);
  const t0 = useRef<{ p: number; at: number } | null>(null);
  const [eta, setEta] = useState<number | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => setErr(""), [job?.status]);  // a stop/resume error belongs to the state it was about
  useEffect(() => {
    if (!job || job.status !== "running") return;
    const now = Date.now() / 1000, p = job.progress ?? 0;
    if (!t0.current || p < t0.current.p) t0.current = { p, at: now };
    const dp = p - t0.current.p, dt = now - t0.current.at;
    setEta(dp > 0.01 && dt > 1 ? (dt / dp) * (1 - p) : null);
  }, [job?.progress, job?.status]);
  useEffect(() => { if (job && ["done", "failed", "cancelled"].includes(job.status)) st.refresh(); }, [job?.status]);
  useEffect(() => { if (job?.status === "done") { const x = setTimeout(() => st.untrack(id), 12000); return () => clearTimeout(x); } }, [job?.status]);
  if (!job) return null;
  const n = JOB_NAMES[job.kind] ?? [job.kind, job.kind];
  const s = jobState(job);
  const pct = Math.round((job.status === "done" ? 1 : job.progress ?? 0) * 100);
  return <div className={`card ${job.status}`}>
    <div className="head">
      <Icon name={job.status === "done" ? "check" : job.status === "failed" ? "alert" : "refresh"} size={15} />
      <b>{t(n[0], n[1])} <span className="muted">#{job.id}</span></b>
      <span className={`chip ${s.tone}`}>{t(...s.label)}</span>
      {job.status === "running" && job.cancellable && <button className="iconbtn" style={{ width: 26, height: 26 }} title={t("중지", "Stop")} aria-label={t("중지", "Stop")} onClick={async () => setErr(await jobAction(id, "cancel"))}><Icon name="stop" size={13} /></button>}
      {["interrupted", "cancelled", "failed"].includes(job.status) && <button className="iconbtn" style={{ width: 26, height: 26 }} title={t("재개", "Resume")} aria-label={t("재개", "Resume")} onClick={async () => setErr(await jobAction(id, "resume"))}><Icon name="play" size={13} /></button>}
      <button className="iconbtn" style={{ width: 26, height: 26 }} title={t("닫기", "Dismiss")} aria-label={t("닫기", "Dismiss")} onClick={() => st.untrack(id)}><Icon name="x" size={13} /></button>
    </div>
    <div className={`bar ${job.status === "done" ? "ok" : job.status === "failed" ? "bad" : ""}`} style={{ marginTop: 8 }}><i style={{ width: `${pct}%` }} /></div>
    <div className="meta"><span>{err || job.message || " "}</span><span className="mono">{pct}%{job.status === "running" && eta ? ` · ${t("남은 시간", "ETA")} ${fmtDur(eta)}` : ""}</span></div>
  </div>;
}
