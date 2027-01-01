import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { Icon } from "./brand/Icons";
import { type Look, wear, worn } from "./look";

export async function api<T = any>(path: string, opts: { method?: string; body?: unknown; keepalive?: boolean } = {}): Promise<T> {
  const body = opts.body ? JSON.stringify(opts.body) : undefined;
  const r = await fetch(path, {
    method: opts.method ?? (opts.body ? "POST" : "GET"),
    headers: opts.body ? { "Content-Type": "application/json" } : undefined,
    body,
    // Browsers limit outstanding keepalive requests to 64 KiB.
    keepalive: opts.keepalive && new Blob([body ?? ""]).size <= 65536,
  });
  if (!r.ok) {
    let msg = `${r.status}`;
    try { msg = (await r.json()).detail ?? msg; } catch { /* non-JSON error body */ }
    throw new Error(typeof msg === "string" ? msg : JSON.stringify(msg));
  }
  return r.headers.get("content-type")?.includes("json") ? r.json() : (r.text() as any);
}

/* The page header and the page itself often ask for the same thing in the same moment: one request answers both.
   Only calls of the same tick share it, so a refresh after a change always reads anew. */
const sameTick = new Map<string, Promise<any>>();
function get<T>(path: string): Promise<T> {
  let p = sameTick.get(path);
  if (!p) { p = api<T>(path); sameTick.set(path, p); setTimeout(() => sameTick.delete(path)); }
  return p;
}

/* Whose data an address gives: another evidence's or case's answer is never shown while the new one is on its way. */
const ownerOf = (path: string | null) => /^\/api\/(?:evidence|cases)\/\d+/.exec(path ?? "")?.[0];

export function useApi<T = any>(path: string | null, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const seq = useRef(0);
  const okPath = useRef<string | null>(null);  // the path the shown data came from
  const load = useCallback(() => {
    const my = ++seq.current;  // drop responses of superseded requests (fast evidence switching)
    if (!path) { setData(null); setLoading(false); return; }
    setLoading(true); setError(null);
    // a failed read never leaves another path's (e.g. another evidence's) answer on screen; a failed refresh of the same path keeps it beside the error
    get<T>(path).then((d) => { if (my === seq.current) { okPath.current = path; setData(d); } },
      (e) => { if (my === seq.current) { if (okPath.current !== path) setData(null); setError(String(e.message)); } })
      .finally(() => my === seq.current && setLoading(false));
  }, [path, ...deps]);
  useEffect(load, [load]);
  const offset = (url: string | null) => /[?&]offset=(\d+)/.exec(url ?? "")?.[1];
  const other = data !== null && (!path || ownerOf(okPath.current) !== ownerOf(path) ||
    (!!ownerOf(path) && offset(okPath.current) !== offset(path)));
  return { data: other ? null : data, error, loading: loading || (!!path && other), reload: load };
}

/* One shared poller per job: every screen showing job #n reads the same request (the dock and a page's
   progress bar used to poll the same job twice). Polling pauses while the tab is hidden. */
const jobCache = new Map<number, any>();
const jobSubs = new Map<number, Set<(j: any) => void>>();
const jobTimers = new Map<number, number>();
const jobBusy = new Set<number>();
const active = (j: any) => j && (j.status === "queued" || j.status === "running");

export function pollJob(id: number) {
  clearTimeout(jobTimers.get(id)); jobTimers.delete(id);
  if (!jobSubs.get(id)?.size || document.hidden || jobBusy.has(id)) return;
  jobBusy.add(id);
  api(`/api/jobs/${id}`).then((j) => { if (!jobSubs.has(id)) return 0; jobCache.set(id, j); jobSubs.get(id)?.forEach((f) => f(j)); release(id); return active(j) ? 500 : 0; }, () => 1500)
    .then((wait) => { jobBusy.delete(id); if (wait && jobSubs.get(id)?.size) jobTimers.set(id, setTimeout(() => pollJob(id), wait)); });
}
document.addEventListener("visibilitychange", () => { if (!document.hidden) jobSubs.forEach((_, id) => (!jobCache.has(id) || active(jobCache.get(id)) || (jobWhole.get(id) && jobCache.get(id).released)) && pollJob(id)); });

/* A result can hold thousands of files. Only the screen that shows it keeps it: once that is left, the state of the job is all that stays here. */
const jobWhole = new Map<number, number>();  // how many screens show the result
const stateOf = (j: any) => (j?.result ? { ...j, result: null, released: true } : j);
function release(id: number) {
  const j = jobCache.get(id);
  if (!jobWhole.get(id) && j && !active(j)) jobCache.set(id, stateOf(j));
}

/** Stop or resume a job, then re-read it (polling had ended for a finished job). Returns an error message or "". */
export async function jobAction(id: number, act: "cancel" | "resume") {
  try { await api(`/api/jobs/${id}/${act}`, { method: "POST" }); return ""; }
  catch (e: any) { return String(e.message); }
  finally { pollJob(id); }
}

/** Poll a job until it finishes. With `whole` false only its state is of interest (the dock), not its result. */
export function useJob(id: number | null, whole = true) {
  const known = () => { const j = id ? jobCache.get(id) : null; return whole ? (j?.released ? null : j ?? null) : stateOf(j) ?? null; };
  const [job, setJob] = useState<any>(known);
  useEffect(() => {
    if (!id) { setJob(null); return; }
    setJob(known());
    const show = whole ? setJob : (j: any) => setJob(stateOf(j));
    let subs = jobSubs.get(id);
    if (!subs) jobSubs.set(id, (subs = new Set()));
    subs.add(show);
    if (whole) jobWhole.set(id, (jobWhole.get(id) ?? 0) + 1);
    const j = jobCache.get(id);
    if (!j || (whole && j.released) || (active(j) && !jobTimers.has(id))) pollJob(id);
    return () => {
      subs!.delete(show);
      if (whole) { jobWhole.set(id, jobWhole.get(id)! - 1); if (!jobWhole.get(id)) jobWhole.delete(id); release(id); }
      if (!subs!.size) { jobSubs.delete(id); clearTimeout(jobTimers.get(id)); jobTimers.delete(id); jobCache.delete(id); }
    };
  }, [id, whole]);
  return job?.id === id ? job : null;
}

type Lang = "ko" | "en";
type State = {
  lang: Lang; setLang: (l: Lang) => void; theme: string; setTheme: (t: string) => void; design: Look; setDesign: (d: Look) => Promise<boolean | null>;
  learn: boolean; setLearn: (b: boolean) => void;
  caseId: number | null; setCaseId: (n: number | null) => void;
  evId: number | null; setEvId: (n: number | null) => void;
  tracked: number[]; track: (id: number) => void; untrack: (id: number) => void;
  bump: number; refresh: () => void;
};
const Ctx = createContext<State>(null as any);
function persisted<T>(key: string, init: T, store: Storage = localStorage): [T, (v: T) => void] {
  const [v, setV] = useState<T>(() => {
    const s = store.getItem("dfc." + key);
    // strings are stored plain, as HSF initLook does (dfc.design / dfc.theme); older JSON values still read
    try { return s === null ? init : JSON.parse(s); } catch { return typeof init === "string" ? (s as T) : init; }
  });
  return [v, (x: T) => { store.setItem("dfc." + key, typeof x === "string" ? x : JSON.stringify(x)); setV(x); }];
}
/** Read before the first picture too (main.tsx): dfc.theme, stored plain or, by 0.3.0, as JSON. */
export const savedTheme = () => (/dark|light/.exec(localStorage.getItem("dfc.theme") ?? "")?.[0] ?? sysTheme());
const sysTheme = () => (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
export function StateProvider({ children }: { children: ReactNode }) {
  const [lang, setLang] = persisted<Lang>("lang", navigator.language.startsWith("ko") ? "ko" : "en");
  const [theme, setTheme] = persisted("theme", savedTheme());
  const [design, showDesign] = useState(worn);  // a saved look whose file is missing is not the one on the page
  const setDesign = async (d: Look) => {
    const ok = await wear(d);
    if (ok) { localStorage.setItem("dfc.design", d); showDesign(d); }
    return ok;
  };
  const [learn, setLearn] = persisted("learn", false);
  const [caseId, setCaseId] = persisted<number | null>("case", null);
  const [evId, setEvId] = persisted<number | null>("ev", null);
  const [tracked, setTracked] = persisted<number[]>("jobs", [], sessionStorage);
  const [bump, setBump] = useState(0);
  useEffect(() => { document.documentElement.dataset.theme = theme; document.documentElement.lang = lang; }, [theme, lang]);
  // The list as it is now: a card's 12 s timer calls the untrack of an earlier render, which must not undo what was tracked since.
  const jobs = useRef(tracked);
  const setJobs = (ids: number[]) => { jobs.current = ids; setTracked(ids); };
  const track = (id: number) => setJobs([...jobs.current.filter((x) => x !== id), id].slice(-6));
  const untrack = (id: number) => setJobs(jobs.current.filter((x) => x !== id));
  return <Ctx.Provider value={{ lang, setLang, theme, setTheme, design, setDesign, learn, setLearn, caseId, setCaseId, evId, setEvId,
    tracked, track, untrack, bump, refresh: () => setBump((b) => b + 1) }}>{children}</Ctx.Provider>;
}
export const useSt = () => useContext(Ctx);

/** Bilingual text: t("한국어", "English"); content titles: tt({ko, en}). */
export function useT() {
  const { lang } = useSt();
  return {
    t: (ko: string, en: string) => (lang === "ko" ? ko : en),
    tt: (o: any) => (o == null ? "" : typeof o === "string" ? o : o[lang] ?? o.ko),
    lang,
  };
}

/** Submit a job; it is tracked in the job dock until dismissed. */
export function useSubmit(ofEvidence = true) {
  const [jid, setJid] = useState<number | null>(null);
  const [err, setErr] = useState("");
  const st = useSt();
  useEffect(() => { if (ofEvidence) setErr(""); }, [st.evId]);
  const any = useJob(jid);
  // another evidence was chosen: this one's results must not stand under the other's name. They are back when it is chosen again.
  const job = ofEvidence && any?.params?.evidence_id != null && any.params.evidence_id !== st.evId ? null : any;
  const submit = async (kind: string, params: any) => {
    setErr("");
    try {
      const id = (await api("/api/jobs", { body: { kind, params, case_id: st.caseId } })).id;
      setJid(id); st.track(id);
      return id;
    } catch (e: any) { setErr(e.message); }
  };
  return { job, submit, err, setJid };
}

/** Current case + evidence objects (shared by every pro screen and the top-bar switcher). */
export function useCase(scope: "context" | "workspace" | "full" = "full") {
  const st = useSt();
  const c = useApi<any>(st.caseId ? `/api/cases/${st.caseId}${scope === "full" ? "" : "/" + scope}` : null, [st.caseId, st.bump]);
  const ev = c.data?.evidence?.find((e: any) => e.id === st.evId) ?? null;
  // pending: a case is chosen but has not arrived yet, which is not the same as "no case chosen"
  return { c: c.data, ev, reload: c.reload, loading: c.loading, pending: !!st.caseId && !c.data && !c.error };
}

/** What a training case was started for ({practice}, {scenario, rev} or {academy}), or null when the case does not say. */
export function trainingOf(c: any): any {
  if (c?.kind !== "training") return null;
  try { const x = JSON.parse(c.description); return x && typeof x === "object" ? x : null; } catch { return null; }
}

/** Learn Mode note: appears only when the learner turns Learn Mode on. */
export function Learn({ children, link }: { children: ReactNode; link?: string }) {
  const { learn } = useSt();
  const { t } = useT();
  if (!learn) return null;
  return <div className="learn" role="note"><Icon name="bulb" /><div>{children}{link && <> <a href={`#/edu/learn/${link}`}>{t("개념 보기", "Open concept")}</a></>}</div></div>;
}

export function useHash() {
  const [h, setH] = useState(location.hash.slice(1) || "/");
  useEffect(() => {
    const f = () => setH(location.hash.slice(1) || "/");
    addEventListener("hashchange", f);
    return () => removeEventListener("hashchange", f);
  }, []);
  return h;
}

export const fmtBytes = (n: number) => {
  if (n == null) return "-";
  const u = ["B", "KiB", "MiB", "GiB", "TiB"]; let i = 0; let x = n;
  while (x >= 1024 && i < u.length - 1) { x /= 1024; i++; }
  return `${x.toFixed(i ? 1 : 0)} ${u[i]}`;
};
export const fmtTs = (s: number | null | undefined) => (s ? new Date(s * 1000).toISOString().replace("T", " ").slice(0, 19) + "Z" : "-");
export const fmtDur = (s: number) => (s < 60 ? `${Math.max(1, Math.round(s))}s` : s < 3600 ? `${Math.floor(s / 60)}m ${Math.round(s % 60)}s` : `${Math.floor(s / 3600)}h ${Math.round((s % 3600) / 60)}m`);

export const JOB_NAMES: Record<string, [string, string]> = {
  hash_evidence: ["해시 계산", "Hashing"], recover_deleted: ["삭제 파일 복구", "Deleted recovery"], carve: ["파일 카빙", "Carving"],
  image: ["디스크 이미징", "Imaging"], partition_scan: ["파티션 스캔", "Partition scan"], build_lab: ["실습 이미지 생성", "Building lab"],
  artifacts: ["아티팩트 분석", "Artifact analysis"], timeline: ["타임라인 생성", "Timeline"], import_dataset: ["공개 샘플 가져오기", "Importing sample"],
};
export const STATUS_NAMES: Record<string, [string, string]> = {
  queued: ["대기", "queued"], running: ["실행 중", "running"], done: ["완료", "done"], failed: ["실패", "failed"],
  cancelled: ["취소됨", "cancelled"], interrupted: ["중단됨 · 재개 가능", "interrupted · resumable"],
};

/** Label and chip colour of a job. "Done" is never said without the items that are missing from the result. */
export function jobState(job: any): { label: [string, string]; tone: string } {
  const label = STATUS_NAMES[job.status] ?? [job.status, job.status];
  if (job.status === "done" && job.gaps) return { label: [`완료 · 빠진 항목 ${job.gaps}`, `done · ${job.gaps} not covered`], tone: "warn" };
  return { label, tone: job.status === "done" ? "ok" : job.status === "failed" ? "bad" : job.status === "running" ? "amber" : "" };
}

/** What had to be assumed to show times in UTC (FAT and syslog record no time zone). */
export function Assumptions({ items }: { items: { ko: string; en: string }[] }) {
  const { t, tt } = useT();
  const seen = new Map(items.map((x) => [x.en, x]));
  if (!seen.size) return null;
  return <div className="stack" style={{ gap: 6 }}>{[...seen.values()].map((x) => <p key={x.en} className="small" style={{ margin: 0 }}><span className="chip warn"><Icon name="info" />{t("시각 가정", "Time assumption")}</span> {tt(x)}</p>)}</div>;
}

/** Compact inline job status (the dock shows the same job globally). */
export function JobBar({ job }: { job: any }) {
  const { t } = useT();
  const [err, setErr] = useState("");
  useEffect(() => setErr(""), [job?.status]);  // a stop/resume error belongs to the state it was about
  if (!job) return null;
  const n = JOB_NAMES[job.kind] ?? [job.kind, job.kind];
  const s = jobState(job);
  const pct = Math.round((job.progress ?? 0) * 100);
  return (
    <div className="panel pad" style={{ margin: "10px 0" }}>
      <div className="row" style={{ justifyContent: "space-between" }}>
        <span><b>{t(n[0], n[1])}</b> <span className="muted">#{job.id}</span> · <span className={`chip ${s.tone}`}>{t(...s.label)}</span>
          {job.message && <span className="muted small"> {job.message}</span>}</span>
        <span className="row">
          {job.status === "running" && job.cancellable && <button className="btn ghost small" onClick={async () => setErr(await jobAction(job.id, "cancel"))}><Icon name="stop" />{t("중지", "Stop")}</button>}
          {["interrupted", "cancelled", "failed"].includes(job.status) && <button className="btn ghost small" onClick={async () => setErr(await jobAction(job.id, "resume"))}><Icon name="play" />{t("재개", "Resume")}</button>}
          <span className="mono">{pct}%</span>
        </span>
      </div>
      <div className={`bar ${job.status === "done" ? "ok" : job.status === "failed" ? "bad" : ""}`} style={{ marginTop: 8 }}><i style={{ width: `${job.status === "done" ? 100 : pct}%` }} /></div>
      {err && <p className="err" role="alert">{err}</p>}
      {job.provenance && <Prov p={job.provenance} />}
    </div>
  );
}

/** What the finished copy does not cover, and older copies that were left as they are. */
export function CopyNotes({ r }: { r: any }) {
  const { t } = useT();
  return <>
    {(r.limits ?? []).map((x: string) => <p key={x} className="small"><span className="chip bad"><Icon name="alert" />{t("확인 필요", "Check this")}</span> {x}</p>)}
    {(r.kept ?? []).map((x: string) => <p key={x} className="small"><span className="chip warn"><Icon name="info" />{t("이전 복제본은 그대로 두고 새로 복제함", "older copy kept, copied anew")}</span> {x}</p>)}
  </>;
}

/** After a refusal that only the user can settle (is the right source connected?), and beside a finished copy that is not to be relied on:
 * starting again would only show that one once more. */
export function CopyAnew({ job, submit }: { job: any; submit: (kind: string, params: any) => void }) {
  const { t } = useT();
  const r = job?.status === "done" ? job.result : null, doubtful = r?.source_match === false || (r?.partly_compared && r.source_match == null), holes = !doubtful && r?.bad_bytes > 0;
  if (!doubtful && !holes && !(job?.status === "failed" && job.message?.startsWith("NameTaken"))) return null;
  return <p className="row small">
    <button className="btn ghost small" onClick={() => submit("image", { ...job.params, fresh: true })}><Icon name="imaging" />{t("새 파일로 처음부터 복제", "Copy anew to a new file")}</button>
    <span className="muted">{holes ? t("연결이 잠깐 끊겨서 못 읽은 곳일 수도 있어요. 고장 나는 디스크는 읽을수록 나빠질 수 있으니 연결 문제가 의심될 때만 하세요. 이전 복제본은 그대로 둡니다.", "A loose connection can cause unread areas too. A failing disk gets worse with every read, so do this only if you suspect the connection. The older copy stays as it is.")
      : t("지금 연결된 원본이 맞는지 먼저 확인하세요. 이전 복제본은 그대로 둡니다.", "First make sure that the right source is connected. The older copy stays as it is.")}</span></p>;
}

export function Prov({ p, label }: { p: any; label?: string }) {
  const { t } = useT();
  if (!p) return null;
  return <details style={{ marginTop: 8 }}><summary>{label ?? t("실행 명령·출처 (엔진, 버전, 명령, 입력 해시)", "Command & provenance (engine, version, command, input hash)")}</summary>
    <div className="prov">{typeof p === "string" ? p : JSON.stringify(p, null, 1)}</div></details>;
}

/** Renders the small markdown subset used in content (**bold**, `code`, lists, paragraphs). */
export function Md({ src }: { src: string }) {
  const inline = (s: string) => s.split(/(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)/g).map((p, i) =>
    p.startsWith("**") ? <b key={i}>{p.slice(2, -2)}</b> : p.startsWith("`") ? <code key={i}>{p.slice(1, -1)}</code> :
      p.startsWith("*") && p.length > 2 ? <i key={i}>{p.slice(1, -1)}</i> : p);
  const blocks = (src ?? "").trim().split(/\n\s*\n/);
  return <div className="prose">{blocks.map((b, i) => {
    const lines = b.split("\n").map((l) => l.trim());
    if (lines.every((l) => l.startsWith("- "))) return <ul key={i}>{lines.map((l, j) => <li key={j}>{inline(l.slice(2))}</li>)}</ul>;
    return <p key={i}>{inline(lines.join(" "))}</p>;
  })}</div>;
}

/** Engine availability (from /api/system), for engine pickers. */
/** Same product on both systems; only a few hints (paths, device rules) differ. */
export function usePlatform() {
  const { data } = useApi<any>("/api/system");
  return { version: data?.version as string | undefined, timezone: data?.timezone as string | undefined, win: data?.platform === "windows", edition: data?.edition as string | null, devices: data?.real_devices as { enabled: boolean; reason: { ko: string; en: string } | null } | undefined };
}

const host = (window as any).chrome?.webview;  // only inside the DFC desktop window (Windows)
export const canPickFile = !!host;
/** Native "open file" dialog of the desktop window. Returns the chosen path, or null when cancelled. */
export function pickFile(): Promise<string | null> {
  return new Promise((done) => {
    const f = (e: any) => { if (e.data?.type !== "picked") return; host.removeEventListener("message", f); done(e.data.path ?? null); };
    host.addEventListener("message", f); host.postMessage({ type: "pick-file" });
  });
}

export function useEngines() {
  const { data, error } = useApi<any>("/api/system");
  return { list: (data?.engines ?? []) as any[], has: (id: string) => (data?.engines ?? []).some((e: any) => e.id === id && e.available), sys: data, error };
}
