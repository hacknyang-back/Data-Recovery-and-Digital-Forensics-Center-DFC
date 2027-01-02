import { useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode, useCallback, type ImgHTMLAttributes } from "react";
import { area, type Status } from "./areas";
import { Cat, type Mood } from "./brand/Cat";
import { Icon } from "./brand/Icons";
import { api, useCase, useSt, useT } from "./lib";

export function StatusChip({ s }: { s: Status }) {
  const { t } = useT();
  if (s === "verified") return <span className="chip ok" title={t("실제 엔진과 실제·실습 데이터로 자동 테스트에서 검증됨", "Verified by automated tests with real engines and real/lab data")}><Icon name="check" />{t("검증됨", "Verified")}</span>;
  if (s === "sim") return <span className="chip sim" title={t("교육용 시뮬레이션", "Educational simulation")}>{t("시뮬레이션", "Simulation")}</span>;
  return <span className="chip outline" title={t("구현됨, 자동 검증 범위 밖의 부분이 있음", "Implemented; parts are outside automated verification")}>{t("구현", "Implemented")}</span>;
}

/** Page header. `id` pulls title, description and honest status from the area registry. */
export function Page({ id, title, desc, actions, children, full, extra }: { id?: string; title?: ReactNode; desc?: ReactNode; actions?: ReactNode;
  children: ReactNode; full?: boolean; extra?: ReactNode }) {
  const { t, lang } = useT();
  const a = id ? area(id) : undefined;
  return (
    <div className={`page ${full ? "full" : ""}`}>
      <div className="phead">
        <div className="t">
          <h1>{title ?? (a && (lang === "ko" ? a.ko : a.en))} {a && <StatusChip s={a.status} />} {extra}</h1>
          {(desc ?? a) && <p>{desc ?? (a && t(a.dko, a.den))}</p>}
        </div>
        {actions && <div className="actions">{actions}</div>}
      </div>
      {children}
    </div>
  );
}

export function Panel({ title, icon, sub, right, children, flush, className = "", style }: { title?: ReactNode; icon?: string; sub?: ReactNode;
  right?: ReactNode; children: ReactNode; flush?: boolean; className?: string; style?: React.CSSProperties }) {
  return (
    <section className={`panel ${className}`} style={style}>
      {title && <div className="ph"><h3>{icon && <Icon name={icon} />}{title}</h3>{sub && <span className="sub">{sub}</span>}<span className="spacer" />{right}</div>}
      <div className={`pb ${flush ? "flush" : ""}`}>{children}</div>
    </section>
  );
}

/** Dark instrument window (the cat's visor) for visualizations. */
export function Lens({ title, sub, right, children, className = "", style, bodyStyle }: { title?: ReactNode; sub?: ReactNode; right?: ReactNode;
  children: ReactNode; className?: string; style?: React.CSSProperties; bodyStyle?: React.CSSProperties }) {
  return (
    <section className={`lens ${className}`} style={style}>
      {title && <div className="ph"><h3><span className="pr">◉</span>{title}</h3>{sub && <span className="sub">{sub}</span>}<span className="spacer" />{right}</div>}
      <div className="pb" style={bodyStyle}>{children}</div>
    </section>
  );
}

export const Grade = ({ g, lg }: { g: string; lg?: boolean }) => <span className={`grade ${g} ${lg ? "lg" : ""}`} aria-label={`grade ${g}`}>{g}</span>;

export const GRADE_TEXT: Record<string, [string, string, string, string]> = {
  A: ["거의 확실히 복구", "Very likely recoverable", "모든 블록이 비어 있고 내용 구조가 유효", "All blocks free and content valid"],
  B: ["부분 복구", "Partly recoverable", "일부 재할당 또는 구조 검증 실패(조각화 의심)", "Partly reallocated or structure check failed"],
  C: ["덮어써짐", "Overwritten", "모든 블록이 다른 파일에 재할당됨", "All blocks now belong to other files"],
  D: ["위치 정보 없음", "Location lost", "메타데이터에 데이터 위치가 없어 카빙이 필요", "No data location left; carving needed"],
};

export function Empty({ mood = "think", title, children, action }: { mood?: Mood; title: ReactNode; children?: ReactNode; action?: ReactNode }) {
  return <div className="empty"><Cat mood={mood} /><b>{title}</b>{children && <p>{children}</p>}{action}</div>;
}

/** Shown when the current evidence does not fit this screen: lists the case's compatible evidence. */
export function NeedEvidence({ accepts }: { accepts?: string[] }) {
  const { t } = useT();
  const st = useSt();
  const { c, ev, pending } = useCase("context");
  const ok = (c?.evidence ?? []).filter((e: any) => !accepts || accepts.includes(e.kind));
  const fits = !!ev && (!accepts || accepts.includes(ev.kind));
  // nothing usable in this case: look for matching evidence in the other cases
  const [elsewhere, setElsewhere] = useState<{ cid: number; cname: string; e: any }[]>([]);
  useEffect(() => {
    if (fits || !c || ok.length || !accepts) { setElsewhere([]); return; }
    let live = true;
    api<any[]>("/api/cases").then((cs) => Promise.all(cs.filter((x) => x.id !== c.id && x.n_evidence).map((x) => api<any>(`/api/cases/${x.id}/context`))))
      .then((full) => live && setElsewhere(full.flatMap((x) => (x.evidence ?? []).filter((e: any) => accepts.includes(e.kind)).map((e: any) => ({ cid: x.id, cname: x.name, e })))))
      .catch(() => {});
    return () => { live = false; };
  }, [fits, c?.id, ok.length, accepts?.join()]);
  if (fits || pending) return null;
  return (
    <Panel>
      <Empty mood={c ? "think" : "idle"} title={!c ? t("작업할 사건을 고르세요", "Pick a case to work on") : ev ? t("이 화면에 맞지 않는 증거입니다", "This evidence does not fit this screen") : t("분석할 증거를 고르세요", "Pick evidence to analyze")}
        action={<div className="row" style={{ justifyContent: "center" }}>
          {!c && <a className="btn" href="#/cases"><Icon name="cases" />{t("사건 열기·만들기", "Open or create a case")}</a>}
          {!c && <a className="btn ghost" href="#/edu/practice"><Icon name="practice" />{t("실습 이미지로 시작", "Start with a practice image")}</a>}
          {c && ok.map((e: any) => <button key={e.id} className="btn ghost" onClick={() => st.setEvId(e.id)}><Icon name="disk" />#{e.id} {e.label} <span className="chip">{e.kind}</span></button>)}
          {c && !ok.length && elsewhere.slice(0, 4).map(({ cid, cname, e }) => <button key={e.id} className="btn ghost" onClick={() => { st.setCaseId(cid); st.setEvId(e.id); }}
            title={cname}><Icon name="cases" />{t(`사건 #${cid}의`, `Case #${cid}:`)} {e.label} <span className="chip">{e.kind}</span></button>)}
          {c && !ok.length && <a className="btn ghost" href="#/pro/case">{t("사건에 증거 등록하기", "Add evidence to the case")}</a>}
        </div>}>
        {accepts && t(`이 화면이 다루는 형식: ${accepts.join(", ")}`, `This screen handles: ${accepts.join(", ")}`)}
      </Empty>
    </Panel>
  );
}

export function KV({ rows }: { rows: [ReactNode, ReactNode][] }) {
  return <dl className="kv">{rows.filter((r) => r[1] !== undefined && r[1] !== null && r[1] !== "").map(([k, v], i) => <FragmentKV key={i} k={k} v={v} />)}</dl>;
}
const FragmentKV = ({ k, v }: { k: ReactNode; v: ReactNode }) => <><dt>{k}</dt><dd>{v}</dd></>;

export function Tabs<T extends string>({ tabs, on, set }: { tabs: [T, ReactNode, number?][]; on: T; set: (t: T) => void }) {
  return <div className="tabs" role="tablist">{tabs.map(([k, l, n]) => <button key={k} role="tab" aria-selected={on === k} className={on === k ? "on" : ""} onClick={() => set(k)}>
    {l}{n !== undefined && <span className="n">{n}</span>}</button>)}</div>;
}

export function Seg<T extends string | number>({ opts, on, set, label }: { opts: [T, ReactNode][]; on: T; set: (v: T) => void; label?: string }) {
  return <div className="seg" role="radiogroup" aria-label={label}>{opts.map(([k, l]) => <button key={String(k)} role="radio" aria-checked={on === k}
    className={on === k ? "on" : ""} onClick={() => set(k)}>{l}</button>)}</div>;
}

/** Resizable multi-pane layout (forensic tree / results / inspector). Widths in px, persisted per key. */
export function Split({ id, init, min = 220, children, style }: { id: string; init: number[]; min?: number; children: ReactNode[]; style?: React.CSSProperties }) {
  const [w, setW] = useState<number[]>(() => { try { return JSON.parse(localStorage.getItem("dfc.split." + id) ?? "") ?? init; } catch { return init; } });
  const [drag, setDrag] = useState<number | null>(null);
  useEffect(() => {
    if (drag === null) return;
    const mv = (e: PointerEvent) => setW((cur) => { const n = [...cur]; n[drag] = Math.max(min, n[drag] + e.movementX); return n; });
    const up = () => { setDrag(null); };
    addEventListener("pointermove", mv); addEventListener("pointerup", up, { once: true });
    return () => { removeEventListener("pointermove", mv); removeEventListener("pointerup", up); };
  }, [drag]);
  useEffect(() => { if (drag === null) localStorage.setItem("dfc.split." + id, JSON.stringify(w)); }, [drag, w]);
  const cols = children.map((_, i) => (i < w.length ? `minmax(0, min(${w[i]}px, ${Math.floor(70 / w.length)}%)) 10px` : "minmax(0, 1fr)")).join(" ");
  return <div className="split3" style={{ gridTemplateColumns: cols, ...style }}>
    {children.map((c, i) => <Frag key={i}><div className="pane">{c}</div>
      {i < w.length && <div className={`splitter ${drag === i ? "drag" : ""}`} role="separator" aria-orientation="vertical" tabIndex={0}
        onPointerDown={(e) => { e.preventDefault(); setDrag(i); }}
        onKeyDown={(e) => { if (e.key === "ArrowLeft" || e.key === "ArrowRight") setW((cur) => { const n = [...cur]; n[i] = Math.max(min, n[i] + (e.key === "ArrowLeft" ? -24 : 24)); return n; }); }} />}</Frag>)}
  </div>;
}
const Frag = ({ children }: { children: ReactNode }) => <>{children}</>;

/** Virtualized table: renders only visible rows, so 100k results stay smooth. */
export function VTable<R>({ rows, anchor, cols, rowH: wanted, height = 480, onRow, selected, empty }: {
  rows: R[]; anchor?: R | null; cols: { h: ReactNode; w: string; r: (x: R) => ReactNode; cls?: string }[]; rowH?: number; height?: number | string;
  onRow?: (x: R, i: number) => void; selected?: (x: R) => boolean; empty?: ReactNode }) {
  const dense = useSt().design === "dense";
  const rowH = wanted ?? (dense ? 28 : 34);
  const ref = useRef<HTMLDivElement>(null);
  const [top, setTop] = useState(0);
  const [vh, setVh] = useState(600);
  useEffect(() => {
    const el = ref.current; if (!el) return;
    const ro = new ResizeObserver(() => setVh(el.clientHeight)); ro.observe(el);
    return () => ro.disconnect();
  }, []);
  useEffect(() => {
    if (anchor == null || !ref.current) return;
    const i = rows.indexOf(anchor);
    if (i < 0) return;
    const el = ref.current;
    if (i * rowH < el.scrollTop || (i + 1) * rowH + 34 > el.scrollTop + el.clientHeight)
      el.scrollTop = Math.max(0, i * rowH - el.clientHeight / 2 + rowH);
  }, [rows, anchor, rowH]);
  const tpl = cols.map((c) => c.w).join(" ");
  const first = Math.max(0, Math.min(rows.length - 1, Math.floor(top / rowH)) - 8);
  const last = Math.min(rows.length, Math.ceil((top + vh) / rowH) + 8);
  return <div ref={ref} className="vt" style={{ height }} onScroll={(e) => setTop((e.target as HTMLDivElement).scrollTop)} role="table">
    <div className="vhead" style={{ gridTemplateColumns: tpl }} role="row">{cols.map((c, i) => <div key={i} role="columnheader" className={c.cls}>{c.h}</div>)}</div>
    <div style={{ height: rows.length * rowH, position: "relative" }}>
      {rows.slice(first, last).map((r, k) => { const i = first + k; return (
        <div key={i} role="row" className={`vrow ${selected?.(r) ? "sel" : ""}`} style={{ top: i * rowH, height: rowH, gridTemplateColumns: tpl }}
          onClick={() => onRow?.(r, i)} tabIndex={onRow ? 0 : undefined} onKeyDown={(e) => { if (e.key === "Enter" && e.target === e.currentTarget) onRow?.(r, i); }}>
          {cols.map((c, j) => <div key={j} role="cell" className={c.cls}>{c.r(r)}</div>)}</div>); })}
    </div>
    {!rows.length && empty}
  </div>;
}

/** A picture in a VGrid. When its card is scrolled past, the request stops with it: otherwise thousands wait in line, each keeping its card alive. */
export function Pic({ src, ...rest }: ImgHTMLAttributes<HTMLImageElement> & { src: string }) {
  const ref = useCallback((el: HTMLImageElement | null) => {
    if (!el) return;
    if (el.getAttribute("src") !== src) el.src = src;
    return () => el.removeAttribute("src");
  }, [src]);
  return <img ref={ref} loading="lazy" src={src} {...rest} />;
}

/** Virtualized grid of cards of one height, in the page's own scroll area: only the cards in sight exist, however many results there are. */
export function VGrid<R>({ items, min, gap = 12, r }: { items: R[]; min: number; gap?: number; r: (x: R, i: number) => ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  const [g, setG] = useState({ cols: 4, row: 220, from: 0, to: 6 });
  useLayoutEffect(() => {
    const el = ref.current, area = el?.closest("main"); if (!el || !area) return;
    const look = () => {
      const cols = Math.max(1, Math.floor((el.clientWidth + gap) / (min + gap)));
      const row = ((el.firstElementChild?.firstElementChild as HTMLElement | null)?.offsetHeight || 208) + gap;
      const top = area.getBoundingClientRect().top - el.getBoundingClientRect().top;
      const from = Math.max(0, Math.floor(top / row) - 2), to = Math.ceil((top + area.clientHeight) / row) + 2;
      setG((o) => (o.cols === cols && o.row === row && o.from === from && o.to === to ? o : { cols, row, from, to }));
    };
    look();
    const ro = new ResizeObserver(look); ro.observe(el); ro.observe(area);
    area.addEventListener("scroll", look, { passive: true });
    return () => { ro.disconnect(); area.removeEventListener("scroll", look); };
  }, [items.length, min, gap]);
  const rows = Math.ceil(items.length / g.cols), from = Math.min(g.from, Math.max(0, rows - 1));
  return <div ref={ref} style={{ height: Math.max(0, rows * g.row - gap), position: "relative", overflow: "hidden" }}>
    <div style={{ position: "absolute", inset: `${from * g.row}px 0 auto`, display: "grid", gridTemplateColumns: `repeat(${g.cols}, minmax(0, 1fr))`, gap }}>
      {items.slice(from * g.cols, Math.max(g.to, from + 1) * g.cols).map((x, k) => r(x, from * g.cols + k))}
    </div>
  </div>;
}

export function Drawer({ title, onClose, children }: { title: ReactNode; onClose: () => void; children: ReactNode }) {
  useEffect(() => { const k = (e: KeyboardEvent) => e.key === "Escape" && onClose(); addEventListener("keydown", k); return () => removeEventListener("keydown", k); }, []);
  return <><div className="overlay" style={{ background: "rgba(5,9,14,.25)" }} onClick={onClose} />
    <aside className="drawer" role="dialog" aria-label={typeof title === "string" ? title : "details"}>
      <div className="dh"><h3 style={{ flex: 1, fontSize: 15 }}>{title}</h3><button className="iconbtn" onClick={onClose} aria-label="close"><Icon name="x" /></button></div>
      <div className="db">{children}</div></aside></>;
}

export function Stat({ label, value, sub, icon, tone }: { label: ReactNode; value: ReactNode; sub?: ReactNode; icon?: string; tone?: string }) {
  return <div className="panel stat" style={tone ? { boxShadow: `inset 3px 0 0 ${tone}` } : undefined}><small>{icon && <Icon name={icon} size={14} />}{label}</small><b>{value}</b>{sub && <span>{sub}</span>}</div>;
}

/** Ordered sequence only (wizards, procedures). */
export function Steps({ items, at }: { items: ReactNode[]; at: number }) {
  return <div className="steps">{items.map((x, i) => <div key={i} className={i === at ? "on" : i < at ? "done" : ""} aria-current={i === at ? "step" : undefined}>
    <i>{i < at ? "✓" : i + 1}</i>{x}</div>)}</div>;
}

export function useDebounced<T>(v: T, ms = 200) {
  const [d, setD] = useState(v);
  useEffect(() => { const id = setTimeout(() => setD(v), ms); return () => clearTimeout(id); }, [v, ms]);
  return d;
}

export function useSorted<R>(rows: R[], init: { key: keyof R | null; dir: 1 | -1 }) {
  const [s, setS] = useState(init);
  const sorted = useMemo(() => (s.key ? [...rows].sort((a: any, b: any) => (a[s.key!] > b[s.key!] ? s.dir : a[s.key!] < b[s.key!] ? -s.dir : 0)) : rows), [rows, s]);
  return { sorted, s, sortBy: (k: keyof R) => setS({ key: k, dir: s.key === k ? (-s.dir as 1 | -1) : 1 }) };
}

/** Where a content item is shown. */
const ROUTE: Record<string, string> = { concepts: "edu/learn", visuals: "edu/visual", practice: "edu/practice", scenarios: "edu/investigation",
  assessment: "edu/assessment", features: "pro", glossary: "edu/learn", easy: "edu/easy" };
const FEATURE_ROUTE: Record<string, string> = { "f01-disk-explorer": "disk", "f02-deleted-recovery": "deleted", "f03-partition-recovery": "partition",
  "f04-carving": "carving", "f05-media-recovery": "media", "f06-imaging": "imaging", "f07-hex": "hex", "f08-memory": "memory", "f09-windows": "windows",
  "f10-linux": "linux", "f11-network": "network", "f12-browser-meta": "metadata", "f13-timeline": "timeline", "f14-evidence": "evidence", "f15-reports": "reports", "f16-case": "case" };
export function hrefOf(r: any) {
  if (r.kind === "features") return `#/pro/${r.route ?? FEATURE_ROUTE[r.id] ?? ""}`;
  if (r.kind === "assessment") return "#/edu/assessment";
  return `#/${ROUTE[r.kind]}/${r.id}`;
}

export function Sources({ items }: { items: any[] }) {
  const { t, tt } = useT();
  return <details className="small"><summary>{t("근거 자료", "Sources")} ({items.length})</summary>
    <ul style={{ margin: "6px 0 0", paddingLeft: 18 }}>{items.map((x) => <li key={x.url}><a href={x.url} target="_blank" rel="noreferrer">{x.title}</a>{x.says && <> · {tt(x.says)}</>}</li>)}</ul></details>;
}
