import { useMemo, useState, type ReactNode } from "react";
import { area } from "../areas";
import { Cat } from "../brand/Cat";
import { Icon } from "../brand/Icons";
import { api, fmtTs, JobBar, Learn, Prov, useApi, useCase, useEngines, useJob, useSt, useSubmit, useT } from "../lib";
import { Empty, KV, Lens, NeedEvidence, Page, Panel, Stat, Tabs, VTable } from "../ui";

/** Runs the `artifacts` job for the current evidence (if it fits) and loads its latest stored result. */
function useArtifacts(accepts: string[], extra: Record<string, unknown> = {}) {
  const { ev } = useCase();
  const evId = ev && accepts.includes(ev.kind) ? ev.id : null;
  const { job, submit, err } = useSubmit();
  const { data, loading } = useApi<any>(evId ? `/api/evidence/${evId}/artifacts` : null, [evId, job?.status]);
  const run = () => evId && submit("artifacts", { evidence_id: evId, ...extra });
  return { data, loading, job, err, run, evId, ev };
}
type A = ReturnType<typeof useArtifacts>;

function RunBar({ a, label, note }: { a: A; label: string; note?: ReactNode }) {
  const { t } = useT();
  if (!a.evId) return null;
  const errors: string[] = (a.data?.partitions ?? []).flatMap((p: any) => [...(p.errors ?? []), ...(p.windows?.errors ?? [])]);  // v0.3.1 kept some there
  const limits: string[] = [...(a.data?.limits ?? []), ...(a.data?.partitions ?? []).flatMap((p: any) => p.limits ?? [])];
  return <>
    <Panel>
      <div className="row">
        <button className="btn" disabled={a.job?.status === "running"} onClick={a.run}><Icon name="play" />{a.data ? t("다시 분석", "Analyze again") : label}</button>
        {note}
        <span className="spacer" />
        {a.data && <span className="muted small">{t("마지막 분석", "Last run")} job #{a.data.job} · {t("타임라인에 추가된 이벤트", "events added to timeline")} <b>{a.data.events_added}</b> · <a href="#/pro/timeline">{t("타임라인", "Timeline")}</a></span>}
      </div>
      {a.err && <p className="err">{a.err}</p>}
      <JobBar job={a.job} />
    </Panel>
    {errors.length > 0 && <Panel title={t(`읽지 못한 항목 ${errors.length}개`, `${errors.length} items could not be read`)} icon="alert">
      <p className="muted small">{t("아래 항목은 결과에 들어 있지 않습니다. 나머지는 정상적으로 분석했습니다.", "These are missing from the results below; everything else was analyzed.")}</p>
      <div className="scroll" style={{ maxHeight: 160 }}>{errors.map((e, i) => <div key={i} className="mono small" style={{ overflowWrap: "anywhere" }}>{e}</div>)}</div></Panel>}
    {limits.map((x) => <p key={x} className="small" style={{ margin: 0 }}><span className="chip warn"><Icon name="info" />{t("빠진 부분", "Not covered")}</span> {x}</p>)}
    {!a.loading && !a.data && a.job?.status !== "running" && <Panel><Empty mood="idle" title={t("아직 분석 결과가 없습니다", "No results yet")}>{t("위 버튼으로 실제 엔진 분석을 실행하세요. 결과는 사건에 저장되고 타임라인에 이벤트가 쌓입니다.", "Run the real-engine analysis above. Results are stored in the case and events go to the timeline.")}</Empty></Panel>}
  </>;
}

const Flag = ({ on, children }: { on: boolean; children: ReactNode }) => (on ? <span className="chip bad"><Icon name="alert" />{children}</span> : null);
const M = ({ children }: { children: ReactNode }) => <span className="mono">{children}</span>;

function Table({ head, rows, empty, max = 480 }: { head: ReactNode[]; rows: ReactNode[][]; empty?: string; max?: number }) {
  const { t } = useT();
  const STEP = 200;  // logs hold tens of thousands of rows: draw what is reached by scrolling, not all of them at once
  const [n, setN] = useState(STEP);
  const more = rows.length - n;
  return <div className="scroll" style={{ maxHeight: max }} onScroll={(e) => { const b = e.currentTarget; if (more > 0 && b.scrollTop + b.clientHeight > b.scrollHeight - 600) setN(n + STEP); }}><table className="tbl"><thead><tr>{head.map((h, i) => <th key={i}>{h}</th>)}</tr></thead>
    <tbody>{(more > 0 ? rows.slice(0, n) : rows).map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j}>{c}</td>)}</tr>)}</tbody></table>
    {more > 0 && <button className="btn ghost small" style={{ margin: 10 }} onClick={() => setN(n + STEP)}>{t(`${rows.length.toLocaleString()}개 중 ${n.toLocaleString()}개 표시 · 더 보기`, `${n.toLocaleString()} of ${rows.length.toLocaleString()} shown · more`)}</button>}
    {!rows.length && empty && <p className="muted" style={{ padding: "12px 10px", margin: 0 }}>{empty}</p>}</div>;
}

/** Imports a pinned public sample (SHA-256 verified) into the current case as evidence. */
function SampleImport({ names }: { names: string[] }) {
  const { t } = useT();
  const st = useSt();
  const { data } = useApi<any[]>("/api/datasets");
  const [jid, setJid] = useState<number | null>(null);
  const job = useJob(jid);
  const list = (data ?? []).filter((d) => names.includes(d.name));
  if (!list.length) return null;
  return <Panel title={t("공개 실데이터 샘플", "Real public samples")} icon="download" sub={t("고정된 SHA-256으로 검증해 현재 사건에 증거로 등록", "verified by pinned SHA-256, added to the current case")}>
    <div className="row">{list.map((d) => <button key={d.name} className="btn ghost small" disabled={!st.caseId} title={`${d.source} · ${d.license}`}
      onClick={async () => { const id = (await api(`/api/cases/${st.caseId}/datasets/${d.name}`, { method: "POST" })).job; setJid(id); st.track(id); }}>
      <Icon name={d.available ? "check" : "download"} />{d.name}</button>)}
      {!st.caseId && <span className="muted small">{t("먼저 사건을 여세요.", "Open a case first.")}</span>}</div>
    <JobBar job={job} />
  </Panel>;
}

/** Horizontal bars for counts (event IDs, etc.). */
function Bars({ items, color = "var(--real)", onPick, picked }: { items: [string, number][]; color?: string; onPick?: (k: string) => void; picked?: string | null }) {
  const max = Math.max(1, ...items.map((x) => x[1]));
  return <div style={{ display: "grid", gap: 4 }}>{items.map(([k, n]) => <button key={k} onClick={() => onPick?.(k)} className="row small" aria-pressed={picked === k}
    style={{ border: 0, background: picked === k ? "var(--amber-soft)" : "transparent", padding: "2px 4px", borderRadius: 6, cursor: onPick ? "pointer" : "default", gap: 8 }}>
    <span className="mono" style={{ width: 60, textAlign: "right" }}>{k}</span>
    <span style={{ flex: 1, height: 10, background: "var(--surface-3)", borderRadius: 5, overflow: "hidden" }}><i style={{ display: "block", height: "100%", width: `${(n / max) * 100}%`, background: color }} /></span>
    <span className="mono" style={{ width: 50 }}>{n}</span></button>)}</div>;
}

/* ============================================================== Windows */
export function WindowsPage() {
  const { t } = useT();
  const a = useArtifacts(area("windows")!.accepts!);
  const d = a.data;
  const parts = (d?.partitions ?? []).filter((p: any) => p.windows || p.timestomp);
  const W = useMemo(() => {
    const z = { hives: [] as any[], evtx: [] as any[], lnk: [] as any[], prefetch: [] as any[], recycle: [] as any[], timestomp: [] as any[] };
    for (const p of parts) { for (const k of ["hives", "evtx", "lnk", "prefetch", "recycle"] as const) z[k].push(...(p.windows?.[k] ?? [])); z.timestomp.push(...(p.timestomp ?? [])); }
    return z;
  }, [d]);
  const [tab, setTab] = useState("overview");
  const tabs: [string, ReactNode, number?][] = [["overview", t("개요", "Overview")]];
  if (d?.evtx) tabs.push(["evtx", "EVTX", d.evtx.records.length]);
  if (d?.registry) tabs.push(["reg", t("레지스트리", "Registry")]);
  if (parts.length) tabs.push(["exec", t("실행 흔적", "Execution"), W.prefetch.length + W.lnk.length], ["recycle", t("휴지통", "Recycle Bin"), W.recycle.length],
    ["stomp", t("시각 조작", "Timestomping"), W.timestomp.length], ["derived", t("파생 증거", "Derived evidence"), W.hives.length + W.evtx.length]);
  return <Page id="windows">
    <div className="stack">
      <SampleImport names={["security.evtx", "system.evtx", "NTUSER.DAT", "SYSTEM", "SOFTWARE", "SAM", "Amcache.hve", "NeroInfoTool.lnk", "CMD.EXE-087B4001.pf"]} />
      <NeedEvidence accepts={area("windows")!.accepts} />
      <Learn link="c-timestamps">{t("$STANDARD_INFORMATION 시각은 사용자 프로그램이 바꿀 수 있지만 $FILE_NAME 시각은 커널만 씁니다. $SI 생성 시각이 $FN보다 이르면 시각 조작(timestomping)을 의심합니다.",
        "User programs can rewrite $STANDARD_INFORMATION times, but only the kernel writes $FILE_NAME. $SI created earlier than $FN suggests timestomping.")}</Learn>
      <RunBar a={a} label={t("Windows 아티팩트 분석", "Analyze Windows artifacts")} />
      {d && <>
        <Tabs tabs={tabs} on={tab} set={setTab} />
        {tab === "overview" && <>
          <div className="grid4">
            {d.evtx && <Stat icon="windows" label="EVTX" value={d.evtx.records.length.toLocaleString()} sub={t(`조사 가치 높은 이벤트 ${d.evtx.records.filter((x: any) => x.suspicious).length}`, `${d.evtx.records.filter((x: any) => x.suspicious).length} investigative`)} />}
            {parts.length > 0 && <>
              <Stat icon="play" label={t("실행 흔적 (Prefetch·LNK)", "Execution (Prefetch, LNK)")} value={W.prefetch.length + W.lnk.length} />
              <Stat icon="undelete" label={t("휴지통 $I", "Recycle Bin $I")} value={W.recycle.length} tone="var(--warn)" />
              <Stat icon="alert" label={t("시각 조작 의심", "Timestomp suspects")} value={W.timestomp.length} tone={W.timestomp.length ? "var(--danger)" : undefined} />
              <Stat icon="evidence" label={t("추출한 하이브·EVTX", "Extracted hives & EVTX")} value={W.hives.length + W.evtx.length} sub={t("파생 증거로 등록됨", "registered as derived evidence")} />
            </>}
          </div>
          <div className="say"><Cat mood={W.timestomp.length || W.recycle.length ? "found" : "idle"} /><div className="bubble">
            {W.timestomp.length ? t(`$SI/$FN 시각이 맞지 않는 파일이 ${W.timestomp.length}개 있습니다. '시각 조작' 탭에서 두 시각을 비교해 보세요.`, `${W.timestomp.length} files have mismatched $SI/$FN times. Compare them in the Timestomping tab.`)
              : W.recycle.length ? t(`휴지통에서 삭제 기록 ${W.recycle.length}개를 찾았습니다. 원래 경로와 삭제 시각이 남아 있습니다.`, `Found ${W.recycle.length} Recycle Bin records with original paths and deletion times.`)
                : t("탭을 골라 각 아티팩트를 살펴보세요. 모든 결과는 타임라인에도 들어가 있습니다.", "Pick a tab to explore each artifact. Every result also went to the timeline.")}</div></div>
        </>}
        {tab === "evtx" && d.evtx && <EvtxView r={d.evtx} />}
        {tab === "reg" && d.registry && <RegistryView r={d.registry} />}
        {tab === "exec" && <div className="stack">
          <Panel title="Prefetch" icon="play" sub={t("프로그램이 실행될 때 Windows가 만드는 기록 · 실행 횟수와 마지막 실행 시각", "Written by Windows when a program runs · run count and last run times")} flush>
            <Table head={[t("실행 파일", "Executable"), t("횟수", "Runs"), t("마지막 실행 (UTC)", "Last runs (UTC)"), t("볼륨", "Volume"), t("버전", "Ver"), t("경로", "Path")]}
              rows={W.prefetch.map((x: any) => [<b>{x.executable ?? "?"}</b>, x.run_count ?? "?", <div style={{ display: "grid" }}>{(x.last_runs ?? []).slice(0, 3).map((r: number, i: number) => <M key={i}>{fmtTs(r)}</M>)}</div>,
                <M>{(x.volumes ?? []).map((v: any) => `${v.device.split("\\").pop()} ${v.serial}`).join(", ")}</M>, x.format_version, <M>{x.path}</M>])}
              empty={t("Prefetch 없음 (서버판 Windows나 SSD에서 꺼져 있을 수 있음)", "No Prefetch (may be disabled on servers or SSDs)")} />
          </Panel>
          <Panel title={t("바로가기 LNK", "Shortcuts (LNK)")} icon="link" sub={t("연 파일의 원래 위치·크기·볼륨 일련번호가 남음", "Keeps the opened file's location, size and volume serial")} flush>
            <Table head={[t("LNK", "LNK"), t("대상", "Target"), t("크기", "Size"), t("대상 생성", "Target created"), t("볼륨", "Volume")]}
              rows={W.lnk.map((x: any) => [<M>{x.path}</M>, <b>{x.local_path ?? x.network_path ?? x.relative_path ?? "?"}</b>, x.target_size ?? "", <M>{fmtTs(x.target_created)}</M>,
                <M>{x.drive_serial != null ? `0x${Number(x.drive_serial).toString(16).toUpperCase().padStart(8, "0")}` : ""} {x.volume_label ?? ""}</M>])} empty={t("LNK 없음", "No LNK files")} />
          </Panel>
        </div>}
        {tab === "recycle" && <Panel title={t("휴지통 ($I)", "Recycle Bin ($I)")} icon="undelete" flush>
          <Table head={[t("$I 파일", "$I file"), t("원래 경로", "Original path"), t("크기", "Size"), t("삭제 시각 (UTC)", "Deleted (UTC)")]}
            rows={W.recycle.map((r: any) => [<M>{r.path}</M>, <b>{r.original_path}</b>, r.original_size, <M>{fmtTs(r.deleted)}</M>])} empty={t("없음", "None")} />
        </Panel>}
        {tab === "stomp" && <Panel title={t("시각 조작 의심", "Timestomping suspects")} icon="alert" sub={t("● $SI (사용자가 바꿀 수 있음) ◆ $FN (커널만 씀)", "● $SI (user-writable) ◆ $FN (kernel only)")}>
          {W.timestomp.map((x: any, i: number) => <StompRow key={i} x={x} />)}
          {!W.timestomp.length && <Empty mood="idle" title={t("의심 항목 없음", "None found")}>{t("$SI와 $FN의 생성 시각이 모두 일관됩니다.", "$SI and $FN creation times are consistent.")}</Empty>}
        </Panel>}
        {tab === "derived" && <Panel title={t("추출된 파생 증거", "Extracted derived evidence")} icon="evidence" sub={t("원본에서 꺼내 해시와 연속성 기록을 남긴 사본", "Copies taken from the image, with hashes and custody")} flush>
          <Table head={[t("종류", "Type"), t("경로", "Path"), t("증거", "Evidence")]}
            rows={[...W.hives.map((x: any) => [t("하이브", "hive"), <M>{x.path}</M>, <EvLink id={x.evidence_id} />]), ...W.evtx.map((x: any) => ["EVTX", <M>{x.path}</M>, <EvLink id={x.evidence_id} to="windows" />])]}
            empty={t("하이브·EVTX 없음", "No hives or EVTX")} />
        </Panel>}
        <Prov p={d.provenance} />
      </>}
    </div>
  </Page>;
}

function EvLink({ id, to = "evidence" }: { id: number; to?: string }) {
  const st = useSt();
  return <a className="chip real" href={`#/pro/${to}`} onClick={() => { st.refresh(); st.setEvId(id); }}><Icon name="evidence" />#{id}</a>;
}

function StompRow({ x }: { x: any }) {
  const { tt } = useT();
  const keys = ["created", "modified", "mft_modified", "accessed"].filter((k) => x.si?.[k] || x.fn?.[k]);
  const vals = keys.flatMap((k) => [x.si?.[k], x.fn?.[k]]).filter(Boolean);
  const lo = Math.min(...vals), hi = Math.max(...vals), span = Math.max(1, hi - lo);
  return <div style={{ padding: "10px 0", borderBottom: "1px solid var(--border)" }}>
    <div className="row" style={{ marginBottom: 6 }}><b className="mono" style={{ fontSize: 12.5 }}>{x.path}</b>{x.flags.map((f: any) => <span key={tt(f)} className="chip bad">{tt(f)}</span>)}</div>
    {keys.map((k) => <div key={k} className="row small" style={{ gap: 10 }}>
      <span className="muted" style={{ width: 92 }}>{k}</span>
      <svg viewBox="0 0 400 16" width="100%" height="16" style={{ flex: 1, maxWidth: 520 }}>
        <line x1="4" y1="8" x2="396" y2="8" stroke="var(--border-strong)" />
        {x.si?.[k] && <circle cx={4 + ((x.si[k] - lo) / span) * 392} cy="8" r="5" fill="var(--danger)"><title>{`$SI ${fmtTs(x.si[k])}`}</title></circle>}
        {x.fn?.[k] && <rect x={((x.fn[k] - lo) / span) * 392} y="3" width="9" height="9" transform={`rotate(45 ${4 + ((x.fn[k] - lo) / span) * 392} 8)`} fill="var(--real)"><title>{`$FN ${fmtTs(x.fn[k])}`}</title></rect>}
      </svg>
      <M>{fmtTs(x.si?.[k])}</M><span className="muted">/</span><M>{fmtTs(x.fn?.[k])}</M></div>)}
  </div>;
}

function EvtxView({ r }: { r: any }) {
  const { t, tt } = useT();
  const [onlySus, setOnlySus] = useState(true);
  const [id, setId] = useState<string | null>(null);
  const recs = (r.records as any[]).filter((x) => (!onlySus || x.suspicious) && (!id || String(x.event_id) === id));
  return <div className="grid2" style={{ gridTemplateColumns: "300px minmax(0, 1fr)" }}>
    <Panel title={t("이벤트 ID 분포", "Event IDs")} icon="layers">
      <Bars items={(r.by_event_id ?? []).slice(0, 18).map(([k, n]: any) => [String(k), n])} onPick={(k) => setId(id === k ? null : k)} picked={id} />
    </Panel>
    <Panel title={t("레코드", "Records")} sub={`${recs.length.toLocaleString()} / ${r.records.length.toLocaleString()}`} flush
      right={<label className="row small"><input type="checkbox" checked={onlySus} onChange={(e) => setOnlySus(e.target.checked)} />{t("조사 가치가 높은 이벤트만", "Investigative events only")}</label>}>
      <VTable rows={recs} height={540} cols={[
        { h: "UTC", w: "150px", r: (x) => <M>{fmtTs(x.ts)}</M> }, { h: "ID", w: "56px", r: (x) => <b>{x.event_id}</b> },
        { h: t("의미", "Meaning"), w: "minmax(0,1.2fr)", r: (x) => tt(x.meaning) }, { h: t("사용자", "User"), w: "minmax(0,.7fr)", r: (x) => x.user ?? "" },
        { h: "IP", w: "120px", r: (x) => <M>{x.ip ?? ""}</M> }, { h: t("프로세스", "Process"), w: "minmax(0,1fr)", r: (x) => <M>{x.process ?? ""}</M> }]}
        empty={<p className="muted" style={{ padding: 12 }}>{t("해당 이벤트 없음", "No matching events")}</p>} />
    </Panel>
  </div>;
}

function RegistryView({ r }: { r: any }) {
  const { t } = useT();
  return <Panel title={`${t("레지스트리", "Registry")} · ${r.hive_type ?? ""}`} icon="layers" sub={t("regipy 플러그인 결과", "regipy plugin output")}>
    {Object.entries(r.plugins ?? {}).map(([name, v]: any) => <details key={name} style={{ borderBottom: "1px solid var(--border)", padding: "6px 0" }}>
      <summary><b>{name}</b> <span className="muted">{Array.isArray(v) ? `${v.length} ${t("항목", "entries")}` : ""}</span></summary>
      <div className="prov">{JSON.stringify(v, null, 1).slice(0, 20000)}</div>
      {JSON.stringify(v, null, 1).length > 20000 && <p className="muted small">{t("앞부분만 보입니다. 전체는 사건 JSON 내보내기에 있습니다.", "Only the beginning is shown; the case JSON export has all of it.")}</p>}</details>)}
  </Panel>;
}

/* ============================================================== Linux */
export function LinuxPage() {
  const { t } = useT();
  const [year, setYear] = useState<string>("");
  const a = useArtifacts(area("linux")!.accepts!, year ? { year: +year } : {});
  const d = a.data;
  const parts = (d?.partitions ?? []).filter((p: any) => p.linux);
  return <Page id="linux">
    <div className="stack">
      <NeedEvidence accepts={area("linux")!.accepts} />
      <Learn>{t("전통 syslog 줄(auth.log 등)에는 연도와 시간대가 없습니다. DFC는 로그 파일의 수정 시각(mtime)을 기준으로 거꾸로 읽으며, 월이 커지면 해가 바뀐 것으로 보고 연도를 추정합니다. 확실한 연도를 알면 직접 지정하세요.",
        "Classic syslog lines (auth.log etc.) have no year or time zone. DFC anchors on the log file's mtime and walks backwards, stepping back a year when the month increases. If you know the year, set it.")}</Learn>
      <RunBar a={a} label={t("Linux 아티팩트 분석", "Analyze Linux artifacts")} note={<label className="row small">{t("syslog 연도", "syslog year")}
        <input className="in" type="number" placeholder={t("자동 (mtime 기준)", "auto (from mtime)")} value={year} onChange={(e) => setYear(e.target.value)} style={{ width: 150 }} /></label>} />
      {d?.journal && <JournalView rows={d.journal} />}
      {parts.map((p: any) => <LinuxPart key={p.offset} L={p.linux} />)}
      {d && <Prov p={d.provenance} />}
    </div>
  </Page>;
}

function LinuxPart({ L }: { L: any }) {
  const { t, tt } = useT();
  const [tab, setTab] = useState("auth");
  const [allBrute, setAllBrute] = useState(false);
  // a public server collects hundreds of these: the ones that got in come first, then the most persistent
  const brute = useMemo(() => [...L.brute_force].sort((a: any, b: any) => +!!b.then_success.length - +!!a.then_success.length || b.failures - a.failures), [L]);
  const sus = L.persistence.filter((x: any) => x.suspicious).length + L.history.filter((x: any) => x.suspicious).length;
  const inferred = L.auth.filter((e: any) => e.year_inferred).length;
  return <>
    <Panel title={<>{L.hostname || "?"} <span className="muted" style={{ fontWeight: 400 }}>{(L.os_release.match(/PRETTY_NAME="([^"]+)"/) ?? [])[1]}</span></>} icon="linux">
      <div className="grid4">
        <Stat label={t("계정", "Accounts")} value={L.accounts.length} sub={t(`주의 ${L.accounts.filter((x: any) => x.flags.some((f: any) => (f.ko ?? f) !== "sudo 권한")).length}`, `${L.accounts.filter((x: any) => x.flags.some((f: any) => (f.ko ?? f) !== "sudo 권한")).length} flagged`)} />
        <Stat label={t("인증 이벤트", "Auth events")} value={L.auth.length} sub={inferred ? t(`연도 추정 ${inferred}`, `${inferred} with inferred year`) : undefined} />
        <Stat label={t("무차별 대입", "Brute force")} value={L.brute_force.length} tone={L.brute_force.length ? "var(--danger)" : undefined} />
        <Stat label={t("의심 지속성·명령", "Suspicious persistence/commands")} value={sus} tone={sus ? "var(--warn)" : undefined} />
      </div>
      {L.assumptions.map((x: any) => <p key={tt(x)} className="small" style={{ margin: "10px 0 0" }}><span className="chip warn"><Icon name="info" />{t("가정", "Assumption")}</span> {tt(x)}</p>)}
    </Panel>
    {(allBrute ? brute : brute.slice(0, 5)).map((b: any) => <div key={b.ip} className="panel pad" style={{ boxShadow: "inset 4px 0 0 var(--danger)" }}>
      <div className="row"><Icon name="alert" /><b>{t("무차별 대입", "Brute force")} · <M>{b.ip}</M></b><span className="chip bad">{t(`실패 ${b.failures}회`, `${b.failures} failures`)}</span>
        {b.then_success.length > 0 && <span className="chip bad">{t("이후 로그인 성공", "then logged in")}: {b.then_success.join(", ")}</span>}</div>
      <p className="small muted" style={{ margin: "6px 0 0" }}>{t("시도한 계정", "Users tried")}: {b.users_tried.join(", ")} · <M>{fmtTs(b.first)}</M> – <M>{fmtTs(b.last)}</M></p>
    </div>)}
    {brute.length > 5 && !allBrute && <button className="btn ghost small" style={{ justifySelf: "start" }} onClick={() => setAllBrute(true)}>{t(`무차별 대입 주소 ${brute.length}개 모두 보기`, `Show all ${brute.length} brute-force addresses`)}</button>}
    <Tabs tabs={[["auth", t("인증", "Auth"), L.auth.length], ["acct", t("계정", "Accounts"), L.accounts.length], ["pers", t("지속성", "Persistence"), L.persistence.length],
      ["hist", t("셸 히스토리", "Shell history"), L.history.length], ["pkg", t("패키지", "Packages"), L.packages.length], ...(L.journal.length ? [["jrnl", t("저널", "Journal"), L.journal.length] as [string, string, number]] : [])]} on={tab} set={setTab} />
    <Panel flush>
      {tab === "auth" && <Table head={["UTC", t("유형", "Type"), t("사용자", "User"), "IP", t("명령", "Command"), ""]}
        rows={L.auth.map((e: any) => [<M>{fmtTs(e.ts)}</M>, <span className={`chip ${/fail/.test(e.type) ? "bad" : /login/.test(e.type) ? "ok" : ""}`}>{e.type}</span>, e.user ?? "", <M>{e.ip ?? ""}</M>, <M>{e.command ?? ""}</M>,
          e.year_inferred ? <span className="chip warn" title={t("연도를 mtime으로 추정함", "year inferred from mtime")}>{t("연도 추정", "year inferred")}</span> : ""])} empty={t("없음", "None")} />}
      {tab === "acct" && <Table head={[t("사용자", "User"), "UID", t("셸", "Shell"), t("판단", "Findings")]}
        rows={L.accounts.map((x: any) => [<b>{x.user}</b>, x.uid, <M>{x.shell}</M>, <div className="row" style={{ gap: 4 }}>{x.flags.map((f: any) => <span key={tt(f)} className={`chip ${(f.ko ?? f) === "sudo 권한" ? "" : "bad"}`}>{tt(f)}</span>)}</div>])} />}
      {tab === "pers" && <Table head={[t("종류", "Kind"), t("파일", "File"), t("항목", "Entry")]}
        rows={L.persistence.map((x: any) => [x.kind, <M>{x.file}</M>, <span className="row" style={{ gap: 6 }}><Flag on={x.suspicious}>{t("의심", "suspicious")}</Flag><M>{x.entry}</M></span>])} empty={t("없음", "None")} />}
      {tab === "hist" && <Table head={[t("파일", "File"), "#", t("명령", "Command")]}
        rows={L.history.map((h: any) => [<M>{h.file}</M>, h.n, <span className="row" style={{ gap: 6 }}><Flag on={h.suspicious}>{t("의심", "suspicious")}</Flag><M>{h.command}</M></span>])} empty={t("없음", "None")} />}
      {tab === "pkg" && <Table head={["UTC", t("동작", "Action"), t("패키지", "Package"), t("버전", "Version")]}
        rows={L.packages.map((p: any) => [<M>{fmtTs(p.ts)}</M>, p.action, <b>{p.package}</b>, <M>{p.version}</M>])} empty={t("없음", "None")} />}
      {tab === "jrnl" && <JournalTable rows={L.journal} />}
    </Panel>
  </>;
}

function JournalView({ rows }: { rows: any[] }) {
  const { t } = useT();
  return <Panel title={t("systemd 저널", "systemd journal")} icon="terminal" sub={`${rows.length.toLocaleString()} · ${t("DFC 자체 파서 (journalctl과 교차 검증됨)", "DFC's own parser (cross-checked against journalctl)")}`} flush><JournalTable rows={rows} /></Panel>;
}
function JournalTable({ rows }: { rows: any[] }) {
  const { t } = useT();
  const [q, setQ] = useState("");
  const f = useMemo(() => rows.filter((r) => !q || JSON.stringify(r.fields).toLowerCase().includes(q.toLowerCase())), [rows, q]);
  return <>
    <div style={{ padding: 10 }}><input className="in" style={{ width: 280 }} aria-label={t("저널 필터", "journal filter")} placeholder={t("필터 (유닛, 메시지…)", "Filter (unit, message…)")} value={q} onChange={(e) => setQ(e.target.value)} /></div>
    <VTable rows={f} height={480} cols={[{ h: "UTC", w: "150px", r: (r) => <M>{fmtTs(r.ts)}</M> }, { h: t("유닛·식별자", "Unit / identifier"), w: "200px", r: (r) => r.fields._SYSTEMD_UNIT ?? r.fields.SYSLOG_IDENTIFIER ?? "" },
      { h: t("메시지", "Message"), w: "minmax(0,1fr)", r: (r) => <span title={r.fields.MESSAGE}>{r.fields.MESSAGE ?? ""}</span> }]} />
  </>;
}

/* ============================================================== Memory */
export function MemoryPage() {
  const { t, tt } = useT();
  const a = useArtifacts(area("memory")!.accepts!, { os: "windows" });
  const m = a.data?.memory;
  const vol = useEngines().list.find((e) => e.id === "volatility3");
  const off = !!vol && !vol.available;  // on Windows it is fetched separately; the IOC scan works without it
  const [low, setLow] = useState(false);
  const [pick, setPick] = useState<any>(null);
  const hidden = new Set<number>((m?.results.hidden ?? []).map((h: any) => h.PID));
  const byPid = useMemo(() => new Map<number, any>((m?.results["windows.pslist"] ?? []).map((p: any) => [p.PID, p])), [m]);
  const net = (m?.results["windows.netscan"] ?? []) as any[];
  return <Page id="memory">
    <div className="stack">
      <SampleImport names={["m57-pat-2009-12-05.mem"]} />
      <NeedEvidence accepts={area("memory")!.accepts} />
      <Learn>{t("pslist는 커널의 활성 프로세스 목록을 따라가고, psscan은 메모리 전체에서 프로세스 구조체를 찾습니다. psscan에만 보이는 프로세스는 종료됐거나 목록에서 숨겨진(언링크된) 것입니다.",
        "pslist walks the kernel's active process list; psscan carves process structures from all memory. A process only psscan sees has exited or was unlinked (hidden).")}</Learn>
      {off && <Panel title={t("프로세스 분석: 준비 안 됨", "Process analysis: not set up")} icon="alert">
        <p className="small" style={{ margin: 0 }}>{t("프로세스 목록, 숨김 검사, 인젝션 의심은 Volatility 3가 있어야 나옵니다. 라이선스가 따로 있어 DFC에 넣지 않았습니다. IOC 검색과 다른 화면은 그대로 쓸 수 있습니다.",
          "Process lists, the hidden check and injection hints need Volatility 3. It has a licence of its own and is not part of DFC. The IOC scan and all other screens work without it.")}</p>
        <p className="small" style={{ margin: "6px 0 0" }}>{t("받는 방법", "How to get it")}: <M>{vol.install}</M></p></Panel>}
      <RunBar a={a} label={off ? t("IOC만 찾기", "Scan for IOCs only") : t("메모리 분석 (수 분 소요)", "Analyze memory (takes minutes)")}
        note={<span className="muted small">{off ? t("Volatility 3 없이", "without Volatility 3") : <>Volatility 3 · {t("별도 프로세스", "separate process")}</>}</span>} />
      {m && <>
        {Object.keys(m.errors).length > 0 && <Panel title={t("실행되지 않은 플러그인", "Plugins that did not run")} icon="alert">
          {Object.entries(m.errors).map(([p, e]: any) => <div key={p} className="small"><M>{p}</M>: <span className="muted">{String(e).slice(0, 300)}</span></div>)}</Panel>}
        <div className="grid4">
          <Stat icon="cpu" label={t("프로세스 (pslist)", "Processes (pslist)")} value={m.missing ? "—" : (m.results["windows.pslist"] ?? []).length} sub={m.missing ? t("준비 안 됨", "not set up") : undefined} />
          <Stat label={t("숨김·종료 (psscan만)", "Hidden/exited (psscan only)")} value={m.results.hidden === null ? "—" : hidden.size} tone={hidden.size ? "var(--warn)" : undefined}
            sub={m.missing ? t("준비 안 됨", "not set up") : m.results.hidden === null ? t("pslist·psscan 중 하나가 실패해 비교하지 않음", "not compared: pslist or psscan failed") : undefined} />
          <Stat label={t("인젝션 의심 (malfind)", "Injection hints (malfind)")} value={m.missing ? "—" : (m.results["windows.malfind"] ?? []).length} sub={m.missing ? t("준비 안 됨", "not set up") : undefined} tone={(m.results["windows.malfind"] ?? []).length ? "var(--danger)" : undefined} />
          <Stat label="IOC" value={`${(m.ioc.totals?.urls ?? m.ioc.urls.length).toLocaleString()} URL · ${(m.ioc.totals?.ipv4 ?? m.ioc.ipv4.length).toLocaleString()} IP`} sub={t(`PE 헤더 ${m.ioc.pe_headers}`, `${m.ioc.pe_headers} PE headers`)} />
        </div>
        <div className="grid2" style={{ gridTemplateColumns: "minmax(0, 1.2fr) minmax(0, 1fr)" }}>
          <Lens title={t("프로세스 트리", "Process tree")} sub={t("주황 = psscan에만 보임 · 이름을 누르면 상세", "amber = only seen by psscan · click a name for details")} bodyStyle={{ maxHeight: 560, overflow: "auto" }}>
            {m.results.tree.map((n: any) => <Proc key={n.pid} n={n} hidden={hidden} pick={(pid) => setPick(byPid.get(pid) ?? (m.results.hidden ?? []).find((h: any) => h.PID === pid))} sel={pick?.PID} />)}
          </Lens>
          <div className="stack">
            {pick ? <Panel title={<>{pick.ImageFileName} <span className="muted mono">{pick.PID}</span></>} icon="cpu" right={<button className="iconbtn" onClick={() => setPick(null)} aria-label="close"><Icon name="x" /></button>}>
              <KV rows={[["PID / PPID", `${pick.PID} / ${pick.PPID}`], [t("생성", "Created"), <M>{pick.CreateTime ?? "-"}</M>], [t("종료", "Exited"), pick.ExitTime ? <M>{pick.ExitTime}</M> : undefined],
                [t("명령줄", "Command line"), pick.Args ? <M>{pick.Args}</M> : undefined], [t("숨김 판단", "Hidden check"), hidden.has(pick.PID) ? <span className="chip warn">{(m.results.hidden.find((h: any) => h.PID === pick.PID) ?? {}).reason}</span> : undefined],
                [t("네트워크", "Network"), net.filter((x) => x.PID === pick.PID).length ? <div>{net.filter((x) => x.PID === pick.PID).slice(0, 6).map((x, i) => <div key={i}><M>{x.LocalAddr}:{x.LocalPort} → {x.ForeignAddr}:{x.ForeignPort} {x.State ?? ""}</M></div>)}</div> : undefined]]} />
            </Panel> : <Panel title={t("숨김·종료 프로세스", "Hidden / exited")} icon="eye" flush>
              <Table head={["PID", t("이름", "Name"), t("이유", "Reason")]} rows={(m.results.hidden ?? []).map((h: any) => [h.PID, <b>{h.ImageFileName}</b>, <span className="small">{h.reason}</span>])} empty={m.missing ? t("Volatility 3가 준비되지 않아 확인하지 않았습니다.", "Not checked: Volatility 3 is not set up.") : m.results.hidden === null ? t("pslist·psscan 중 하나가 실패해 비교하지 않았습니다. 아래 플러그인 오류를 확인하세요.", "Not compared: pslist or psscan failed. See the plugin errors.")
                : t("pslist와 psscan이 일치합니다", "pslist and psscan agree")} max={260} />
            </Panel>}
            <Panel title="IOC" icon="search" sub={t("심볼 없이 메모리 전체를 바이트 스캔", "byte scan of the whole image, no symbols needed")}
              right={<label className="row small"><input type="checkbox" checked={low} onChange={(e) => setLow(e.target.checked)} />{t(`낮은 신뢰도 IP도 보기 (${m.ioc.totals?.ipv4_low ?? (m.ioc.ipv4_low ?? []).length})`, `Show low-confidence IPs (${m.ioc.totals?.ipv4_low ?? (m.ioc.ipv4_low ?? []).length})`)}</label>} flush>
              {Array.isArray(m.ioc.ipv4[0]) && <div className="learn" style={{ margin: 12 }}><Icon name="alert" /><span>{t("이 결과는 IP 신뢰도 분류(v0.3) 이전에 만들어졌습니다. '다시 분석'을 누르면 OID 같은 오탐(x.y.0.0, 2.5.29.x)이 낮은 신뢰도로 분리됩니다.",
                "This result predates IP confidence scoring (v0.3). Analyze again to separate OID-like false positives (x.y.0.0, 2.5.29.x) as low confidence.")}</span></div>}
              {capped(m.ioc).length > 0 && <p className="small" style={{ margin: 12 }}><span className="chip warn"><Icon name="info" />{t("일부만 표시", "Shortened")}</span> {t("자주 나온 순서로 앞부분만 저장했습니다", "Only the most frequent values were kept")}: {capped(m.ioc).map(([k, kept, all]) => `${k} ${kept.toLocaleString()} / ${all.toLocaleString()}`).join(" · ")}</p>}
              <Table max={300} head={["IPv4", "n", t("신뢰도", "Confidence"), t("이유", "Why")]}
                rows={[...m.ioc.ipv4, ...(low ? m.ioc.ipv4_low ?? [] : [])].map((x: any) => Array.isArray(x) ? [<M>{x[0]}</M>, x[1], "", ""]
                  : [<M>{x.ip}</M>, x.n, <span className={`chip ${x.confidence === "high" ? "ok" : "warn"}`}>{x.confidence === "high" ? t("높음", "high") : t("낮음", "low")}</span>, <span className="small muted">{tt(x.why)}</span>])} />
              <Table max={220} head={["URL", "n"]} rows={m.ioc.urls.map(([u, n]: any) => [<M>{u}</M>, n])} />
              {m.ioc.emails?.length > 0 && <Table max={160} head={["E-mail", "n"]} rows={m.ioc.emails.map(([u, n]: any) => [<M>{u}</M>, n])} />}
            </Panel>
          </div>
        </div>
        <Panel title={t("프로세스 (pslist)", "Processes (pslist)")} icon="cpu" flush>
          <Table head={["PID", "PPID", t("이름", "Name"), t("생성", "Created"), t("명령줄", "Command line")]}
            rows={(m.results["windows.pslist"] ?? []).map((p: any) => [p.PID, p.PPID, <b>{p.ImageFileName}</b>, <M>{p.CreateTime ?? ""}</M>, <M>{p.Args ?? ""}</M>])} />
        </Panel>
        {(m.results["windows.malfind"] ?? []).length > 0 && <Panel title="malfind" icon="alert" flush>
          <Table head={["PID", t("프로세스", "Process"), t("보호", "Protection"), t("시작", "Start")]} rows={m.results["windows.malfind"].map((x: any) => [x.PID, x.Process, x.Protection, <M>{x["Start VPN"]}</M>])} /></Panel>}
        <Prov p={a.data.provenance} />
      </>}
    </div>
  </Page>;
}

/** IOC lists that hold fewer values than the scan found: [name, kept, found]. Results from before v0.3.1 have no totals: 50 was the cap. */
function capped(ioc: any): [string, number, number][] {
  const names: [string, string][] = [["URL", "urls"], ["IPv4", "ipv4"], ["IPv4 low", "ipv4_low"], ["E-mail", "emails"]];
  return names.map(([n, k]): [string, number, number] => [n, (ioc[k] ?? []).length, ioc.totals?.[k] ?? (ioc[k] ?? []).length]).filter(([, kept, all]) => kept < all);
}

function Proc({ n, depth = 0, hidden, pick, sel }: { n: any; depth?: number; hidden: Set<number>; pick: (pid: number) => void; sel?: number }) {
  const [open, setOpen] = useState(depth < 3);
  return <>
    <div className="mono" style={{ paddingLeft: depth * 18, display: "flex", alignItems: "center", gap: 6, lineHeight: 1.9 }}>
      {n.children.length ? <button onClick={() => setOpen(!open)} aria-label="toggle" style={{ border: 0, background: "transparent", color: "var(--lens-text-2)", cursor: "pointer", width: 16, padding: 0 }}>{open ? "▾" : "▸"}</button> : <span style={{ width: 16, color: "#2A3A4C" }}>·</span>}
      <button onClick={() => pick(n.pid)} style={{ border: 0, background: sel === n.pid ? "rgba(242,178,51,.2)" : "transparent", color: hidden.has(n.pid) ? "#F2B233" : "#fff", cursor: "pointer", fontFamily: "inherit", fontWeight: 600, borderRadius: 4 }}>{n.name}</button>
      <span style={{ color: "var(--lens-text-2)" }}>{n.pid}</span>
      {n.children.length > 0 && !open && <span style={{ color: "var(--lens-text-2)" }}>+{n.children.length}</span>}
    </div>
    {open && n.children.map((c: any) => <Proc key={c.pid} n={c} depth={depth + 1} hidden={hidden} pick={pick} sel={sel} />)}
  </>;
}

/* ============================================================== Browser & metadata */
export function MetadataPage() {
  const { t } = useT();
  const a = useArtifacts(area("metadata")!.accepts!);
  const parts = a.data?.partitions ?? (a.data?.browser ? [{ offset: 0, browser: a.data.browser, metadata: [] }] : []);
  const browsers = parts.flatMap((p: any) => p.browser ?? []);
  const meta = parts.flatMap((p: any) => p.metadata ?? []);
  const gps = meta.filter((m: any) => m.exif?.gps);
  const [tab, setTab] = useState("visits");
  const visits = browsers.flatMap((b: any) => b.visits.map((v: any) => ({ ...v, browser: b.browser }))).sort((x: any, y: any) => x.ts - y.ts);
  const downloads = browsers.flatMap((b: any) => b.downloads.map((v: any) => ({ ...v, browser: b.browser })));
  return <Page id="metadata">
    <div className="stack">
      <NeedEvidence accepts={area("metadata")!.accepts} />
      <Learn>{t("Chrome 시각은 1601-01-01부터의 마이크로초, Firefox는 1970-01-01부터의 마이크로초입니다. 같은 숫자 모양이라도 기준 시점이 다르므로 변환 근거를 함께 남깁니다.",
        "Chrome counts microseconds since 1601-01-01; Firefox counts microseconds since 1970-01-01. Same shape, different epoch, so the conversion is recorded.")}</Learn>
      <RunBar a={a} label={t("브라우저·메타데이터 분석", "Analyze browser & metadata")} />
      {a.data && <>
        <div className="grid4">
          <Stat icon="browser" label={t("방문 기록", "Visits")} value={visits.length} sub={browsers.map((b: any) => b.browser).join(", ")} />
          <Stat icon="download" label={t("다운로드", "Downloads")} value={downloads.length} tone={downloads.length ? "var(--warn)" : undefined} />
          <Stat icon="file" label={t("메타데이터가 있는 파일", "Files with metadata")} value={meta.length} sub={t(`삭제된 파일 ${meta.filter((m: any) => m.deleted).length}`, `${meta.filter((m: any) => m.deleted).length} deleted`)} />
          <Stat icon="map" label={t("GPS 좌표", "GPS fixes")} value={gps.length} tone={gps.length ? "var(--real)" : undefined} />
        </div>
        <Tabs tabs={[["visits", t("방문", "Visits"), visits.length], ["dl", t("다운로드", "Downloads"), downloads.length], ["meta", t("파일 메타데이터", "File metadata"), meta.length]]} on={tab} set={setTab} />
        <Panel flush>
          {tab === "visits" && <VTable rows={visits} height={520} cols={[{ h: "UTC", w: "150px", r: (v: any) => <M>{fmtTs(v.ts)}</M> }, { h: t("브라우저", "Browser"), w: "90px", r: (v: any) => v.browser },
            { h: "URL", w: "minmax(0,1.4fr)", r: (v: any) => <M>{v.url}</M> }, { h: t("제목", "Title"), w: "minmax(0,1fr)", r: (v: any) => v.title }, { h: "", w: "70px", r: (v: any) => v.typed ? <span className="chip amber" title={t("주소창에 직접 입력", "typed in the address bar")}>typed</span> : "" }]}
            empty={<p className="muted" style={{ padding: 12 }}>{t("방문 기록 없음", "No visits")}</p>} />}
          {tab === "dl" && <Table head={["UTC", "URL", t("저장 위치", "Saved to"), t("크기", "Size")]} rows={downloads.map((d: any) => [<M>{fmtTs(d.ts)}</M>, <M>{d.url}</M>, <b>{d.target}</b>, d.size])} empty={t("없음", "None")} />}
          {tab === "meta" && <Table head={[t("파일", "File"), t("내장 파서", "Built-in parser"), "ExifTool"]}
            rows={meta.map((m: any) => [<span className="row" style={{ gap: 6 }}><M>{m.path}</M>{m.deleted && <span className="chip bad">{t("삭제됨", "deleted")}</span>}</span>, <MetaCell m={m} />,
              m.exiftool && Object.keys(m.exiftool).length ? <details><summary>{Object.keys(m.exiftool).length} tags</summary><div className="prov">{JSON.stringify(m.exiftool, null, 1).slice(0, 4000)}</div></details> : <span className="muted">—</span>])} empty={t("없음", "None")} />}
        </Panel>
        <Prov p={a.data.provenance} />
      </>}
    </div>
  </Page>;
}

function MetaCell({ m }: { m: any }) {
  const g = m.exif?.gps;
  if (m.exif) return <span>{m.exif.make} {m.exif.model} · <M>{m.exif.datetime}</M>{g && <> · <a href={`https://www.openstreetmap.org/?mlat=${g.lat}&mlon=${g.lon}#map=15/${g.lat}/${g.lon}`} target="_blank" rel="noreferrer noopener"><Icon name="map" size={13} /> {g.lat}, {g.lon}</a></>}</span>;
  if (m.ooxml) return <span>{m.ooxml.title} · {m.ooxml.author} → {m.ooxml.last_modified_by} · <M>{m.ooxml.modified}</M></span>;
  if (m.pdf) return <span>{m.pdf.author ?? ""} {m.pdf.producer ?? ""} {m.pdf.creationdate ?? ""}</span>;
  return <span className="muted">—</span>;
}
