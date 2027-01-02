import { useMemo, useState } from "react";
import { Cat } from "../brand/Cat";
import { Icon } from "../brand/Icons";
import { api, canPickFile, fmtBytes, fmtTs, JOB_NAMES, JobBar, jobState, Learn, pickFile, Prov, useApi, useCase, useJob, usePlatform, useSt, useT } from "../lib";
import { Empty, KV, Lens, Page, Panel, Stat, Tabs } from "../ui";

const KIND_ICON: Record<string, string> = { raw: "disk", e01: "disk", pcap: "network", memory: "memory", evtx: "windows", registry: "windows", lnk: "windows", prefetch: "windows", journal: "linux", sqlite: "browser" };
/** Where each evidence kind is analyzed (first = primary). */
const OPEN_IN: Record<string, string[]> = { raw: ["disk", "deleted", "windows", "linux", "metadata"], e01: ["disk", "deleted", "windows", "linux"], pcap: ["network"],
  memory: ["memory"], evtx: ["windows"], registry: ["windows"], lnk: ["windows"], prefetch: ["windows"], journal: ["linux"], sqlite: ["metadata"] };
const AREA_NAME: Record<string, [string, string]> = { disk: ["디스크", "Disk"], deleted: ["삭제 복구", "Deleted"], windows: ["Windows", "Windows"], linux: ["Linux", "Linux"],
  metadata: ["브라우저", "Browser"], network: ["네트워크", "Network"], memory: ["메모리", "Memory"] };

/** Integrity from the evidence record and its latest hash job: a hash that could not be read is never "OK". */
function Integrity({ e, c }: { e: any; c: any }) {
  const { t } = useT();
  const job = (c?.jobs ?? []).find((j: any) => j.kind === "hash_evidence" && j.params?.evidence_id === e.id);  // jobs come newest first
  if (job && ["queued", "running"].includes(job.status)) return <span className="chip amber">{e.sha256 ? t("검증 중", "verifying") : t("해시 계산 중", "hashing")}</span>;
  return e.verify_ok ? <span className="chip ok"><Icon name="check" />{t("해시 일치", "hash OK")}</span>
    : e.verify_ok === 0 ? <span className="chip bad"><Icon name="alert" />{t("불일치", "MISMATCH")}</span>
      : e.sha256 ? <span className="chip warn" title={t("마지막 재검증에서 증거를 읽지 못했습니다. 연속성 기록을 확인하세요.", "The last re-verification could not read the evidence. See the custody record.")}><Icon name="alert" />{t("확인 못 함", "not verified")}</span>
        : job?.status === "failed" ? <span className="chip bad" title={job.message}><Icon name="alert" />{t("해시 실패", "hashing failed")}</span>
          : <span className="chip outline">{t("해시 없음 · 재검증으로 계산", "no hash · re-verify to compute")}</span>;
}

/* ============================================================== Cases */
export function CasesPage() {
  const { t } = useT();
  const st = useSt();
  const { data, reload } = useApi<any[]>("/api/cases");
  const [name, setName] = useState("");
  const [f, setF] = useState<"all" | "real" | "training">("all");
  const open = (id: number) => { st.setCaseId(id); st.setEvId(null); location.hash = "/pro/case"; };
  const rows = (data ?? []).filter((c) => f === "all" || c.kind === f);
  return (
    <Page id="cases" actions={<form className="row" onSubmit={async (e) => {
      e.preventDefault(); if (!name.trim()) return;
      const r = await api("/api/cases", { body: { name } }); setName(""); reload(); open(r.id);
    }}><input className="in" style={{ width: 240 }} aria-label={t("새 사건 이름", "New case name")} placeholder={t("새 사건 이름", "New case name")} value={name} onChange={(e) => setName(e.target.value)} />
      <button className="btn"><Icon name="plus" />{t("사건 만들기", "Create case")}</button></form>}>
      <Tabs tabs={[["all", t("전체", "All"), data?.length], ["real", t("실제 사건", "Real cases"), data?.filter((c) => c.kind !== "training").length],
        ["training", t("교육·실습", "Training"), data?.filter((c) => c.kind === "training").length]]} on={f} set={setF} />
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(300px, 1fr))", gap: 14 }}>
        {rows.map((c) => <button key={c.id} className="panel pad" onClick={() => open(c.id)} style={{ textAlign: "left", cursor: "pointer", display: "grid", gap: 8,
          boxShadow: `inset 3px 0 0 ${c.kind === "training" ? "var(--sim)" : "var(--real)"}`, border: st.caseId === c.id ? "1px solid var(--amber)" : undefined }}>
          <div className="row" style={{ justifyContent: "space-between" }}><span className="muted mono">#{c.id}</span>
            {c.kind === "training" ? <span className="chip sim">{t("교육용 데이터", "training data")}</span> : <span className="chip real">{t("실제 증거", "real evidence")}</span>}</div>
          <b style={{ fontSize: 15 }}>{c.name}</b>
          <span className="muted small">{t(`증거 ${c.n_evidence}개`, `${c.n_evidence} evidence`)} · {fmtTs(c.created)}</span>
        </button>)}
      </div>
      {!rows.length && <Panel><Empty mood="idle" title={t("아직 사건이 없습니다", "No cases yet")} action={<a className="btn ghost" href="#/edu/practice"><Icon name="practice" />{t("실습 이미지로 시작", "Start with a practice image")}</a>}>
        {t("위에서 사건을 만들고 이미지·PCAP·메모리 덤프를 등록하세요. 처음이라면 Practice Lab의 실습 이미지가 가장 빠릅니다.", "Create a case above, then add an image, PCAP or memory dump. New here? A Practice Lab image is the fastest start.")}</Empty></Panel>}
    </Page>
  );
}

/* ============================================================== Case Workspace */
function JobHistory({ cid }: { cid: number }) {
  const { t } = useT();
  const st = useSt();
  const [pages, setPages] = useState<number[]>([]);
  const before = pages[pages.length - 1];
  const result = useApi<any>(`/api/cases/${cid}/history${before ? "?before=" + before : ""}`, [st.bump]);
  if (result.error) return <Panel><p role="alert">{result.error}</p>
    <button className="btn" onClick={result.reload}>{t("다시 시도", "Retry")}</button></Panel>;
  if (!result.data || result.loading) return <p role="status">{t("작업 불러오는 중…", "Loading jobs…")}</p>;
  const { items, more } = result.data;
  return <div>
    {(pages.length > 0 || more) && <div className="row">
      <button className="btn ghost" disabled={!pages.length} onClick={() => setPages(pages.slice(0, -1))}>{t("더 최근 작업", "Newer jobs")}</button>
      <span>{pages.length + 1}</span>
      <button className="btn ghost" disabled={!more} onClick={() => setPages([...pages, items[items.length - 1].id])}>{t("이전 작업", "Older jobs")}</button>
    </div>}
    {items.map((j: any) => <JobBar key={j.id} job={j} />)}
    {!items.length && <Panel><Empty mood="idle" title={t("아직 작업이 없습니다", "No jobs yet")} /></Panel>}
  </div>;
}

export function CasePage() {
  const { t, tt } = useT();
  const { win, devices } = usePlatform();
  const st = useSt();
  const { c, reload } = useCase("workspace");
  const [path, setPath] = useState("");
  const [err, setErr] = useState("");
  const [note, setNote] = useState("");
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<any[] | null>(null);
  const [tab, setTab] = useState<"evidence" | "jobs" | "notes" | "audit">("evidence");
  if (!st.caseId) return <Page id="case"><Panel><Empty title={t("열린 사건이 없습니다", "No case open")} action={<a className="btn" href="#/cases">{t("사건 목록", "Cases")}</a>} /></Panel></Page>;
  if (!c) return null;
  let brief: any = null;
  try { brief = JSON.parse(c.description); } catch { /* plain description */ }
  const done = c.counts.done;
  return (
    <Page id="case" title={c.name} desc={tt(brief?.briefing) || c.description || undefined}
      extra={c.kind === "training" ? <span className="chip sim">{t("교육용 실습 데이터", "training data")}</span> : <span className="chip real">{t("실제 증거", "real evidence")}</span>}
      actions={<><a className="btn ghost" href="#/pro/timeline"><Icon name="timeline" />{t("타임라인", "Timeline")}</a><a className="btn ghost" href="#/pro/reports"><Icon name="report" />{t("보고서", "Report")}</a></>}>
      <div className="grid4" style={{ marginBottom: 14 }}>
        <Stat icon="evidence" label={t("증거", "Evidence")} value={c.evidence.length} sub={t(`검증됨 ${c.evidence.filter((e: any) => e.verify_ok).length}`, `${c.evidence.filter((e: any) => e.verify_ok).length} verified`)} />
        <Stat icon="refresh" label={t("작업", "Jobs")} value={c.counts.total} sub={t(`완료 ${done}`, `${done} done`)} />
        <Stat icon="report" label={t("메모·결론", "Notes")} value={c.notes.length} />
        <Stat icon="lock" label={t("감사 기록", "Audit")} value={c.audit_count} tone="var(--amber)" sub={t("모든 행위 기록", "every action logged")} />
      </div>
      <form className="row" style={{ marginBottom: 14 }} onSubmit={async (e) => { e.preventDefault(); if (q.trim()) setHits(await api(`/api/cases/${c.id}/search?q=${encodeURIComponent(q)}`)); }}>
        <input className="in" style={{ flex: 1 }} aria-label={t("사건 검색", "search case")} placeholder={t("사건 전체 검색: 파일명, 해시, 이벤트, 메모", "Search the whole case: file names, hashes, events, notes")} value={q} onChange={(e) => setQ(e.target.value)} />
        <button className="btn ghost"><Icon name="search" />{t("검색", "Search")}</button>
        {hits && <button type="button" className="btn ghost" onClick={() => setHits(null)}><Icon name="x" /></button>}
      </form>
      {hits && <Panel title={t(`검색 결과 ${hits.filter((h) => h.kind !== "error").length}개`, `${hits.filter((h) => h.kind !== "error").length} matches`)} icon="search" flush style={{ marginBottom: 14 }}>
        <div className="scroll" style={{ maxHeight: 260 }}><table className="tbl"><tbody>{hits.map((h, i) => <tr key={i}><td>{h.kind === "error" ? <span className="chip warn">{t("빠졌을 수 있음", "may be incomplete")}</span> : <span className="chip">{h.kind}</span>}</td><td>{h.text}{h.deleted ? <span className="chip bad" style={{ marginLeft: 6 }}>{t("삭제됨", "deleted")}</span> : null}</td></tr>)}
          {!hits.length && <tr><td className="muted">{t("결과 없음", "No matches")}</td></tr>}</tbody></table></div></Panel>}
      <Tabs tabs={[["evidence", t("증거", "Evidence"), c.evidence.length], ["jobs", t("작업", "Jobs"), c.counts.total], ["notes", t("메모·결론", "Notes"), c.notes.length], ["audit", t("감사 기록", "Audit trail")]]} on={tab} set={setTab} />
      {tab === "evidence" && <div className="stack">
        <Learn link="c-hash-integrity">{t("등록하는 순간 MD5·SHA-1·SHA-256을 계산합니다. 나중에 다시 계산해 같으면, 분석이 원본을 바꾸지 않았다는 증명이 됩니다.",
          "MD5, SHA-1 and SHA-256 are computed at registration. Recomputing later and getting the same values proves analysis did not change the evidence.")}</Learn>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(320px, 1fr))", gap: 12 }}>
          {c.evidence.map((e: any) => <div key={e.id} className="panel pad" style={{ display: "grid", gap: 8, borderColor: st.evId === e.id ? "var(--amber)" : undefined }}>
            <div className="row"><Icon name={KIND_ICON[e.kind] ?? "file"} size={20} /><b style={{ flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }} title={e.label}>{e.label}</b><Integrity e={e} c={c} /></div>
            <span className="muted small">#{e.id} · {e.kind} · {fmtBytes(e.size)}{e.is_device ? ` · ${t("실제 장치(읽기 전용)", "device (read-only)")}` : ""}</span>
            <span className="mono small muted" style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>SHA-256 {e.sha256 ?? "…"}</span>
            <div className="row" style={{ gap: 6 }}>{(OPEN_IN[e.kind] ?? []).map((a, i) => <a key={a} className={`btn small ${i ? "ghost" : ""}`} href={`#/pro/${a}`} onClick={() => st.setEvId(e.id)}>{t(...AREA_NAME[a])}</a>)}
              <a className="btn small ghost" href="#/pro/evidence" title={t("증거 센터에서 보기", "Show in Evidence Center")} aria-label={t("증거 센터에서 보기", "Show in Evidence Center")} onClick={() => st.setEvId(e.id)}><Icon name="evidence" /></a></div>
          </div>)}
        </div>
        <Panel title={t("증거 등록", "Add evidence")} icon="plus">
          <form className="row" onSubmit={async (e) => {
            e.preventDefault(); setErr("");
            try { const r = await api(`/api/cases/${c.id}/evidence`, { body: { path } }); setPath(""); reload(); st.track(r.hash_job); /* its card reads the case again when the hash is there */ } catch (x: any) { setErr(x.message); }
          }}>
            <input className="in mono" style={{ flex: 1 }} aria-label={t("증거 경로", "evidence path")} placeholder={win ? t("이미지·E01·PCAP·메모리·EVTX 파일 경로 (예: D:\\evidence\\usb.dd)", "Path to an image, E01, PCAP, memory dump or EVTX file (e.g. D:\\evidence\\usb.dd)")
              : t("이미지·E01·PCAP·메모리·EVTX 경로 또는 장치 (예: /data/usb.dd, /dev/sdb)", "Path to an image, E01, PCAP, memory dump, EVTX, or a device")} value={path} onChange={(e) => setPath(e.target.value)} />
            {canPickFile && <button type="button" className="btn ghost" onClick={async () => { const p = await pickFile(); if (p) setPath(p); }}><Icon name="file" />{t("파일 찾기", "Browse")}</button>}
            <button className="btn"><Icon name="plus" />{t("등록", "Add")}</button>
          </form>
          <p className="muted small" style={{ margin: "8px 0 0" }}><Icon name="lock" size={13} /> {devices?.reason ? <>{t("증거 파일은 읽기 전용으로만 열립니다. 등록 즉시 해시를 계산하고 연속성 기록이 시작됩니다.", "Evidence files are opened read-only. Hashing and the custody record start on registration.")}<br />{tt(devices.reason)}</>
            : t("장치는 읽기 전용으로만 열립니다. 등록 즉시 해시를 계산하고 연속성 기록이 시작됩니다.", "Devices are opened read-only. Hashing and the custody record start on registration.")}</p>
          {err && <p className="err">{err}</p>}
        </Panel>
      </div>}
      {tab === "jobs" && <JobHistory key={c.id} cid={c.id} />}
      {tab === "notes" && <div className="stack">
        <Panel>
          <form className="stack" style={{ gap: 8 }} onSubmit={async (e) => { e.preventDefault(); if (!note.trim()) return; await api(`/api/cases/${c.id}/notes`, { body: { body: note } }); setNote(""); reload(); }}>
            <textarea className="in" rows={3} aria-label={t("메모", "note")} value={note} onChange={(e) => setNote(e.target.value)} placeholder={t("발견 사항과 그 근거 증거(증거 #, 경로, 시각)를 함께 적으세요", "Write a finding with its supporting evidence (evidence #, path, time)")} />
            <div><button className="btn"><Icon name="plus" />{t("메모 추가", "Add note")}</button></div>
          </form>
        </Panel>
        {c.notes.map((n: any) => <div key={n.id} className="panel pad"><p style={{ margin: 0, whiteSpace: "pre-wrap" }}>{n.body}</p><span className="muted small mono">{fmtTs(n.ts)}</span></div>)}
      </div>}
      {tab === "audit" && <Panel flush>{c.audit_count > c.audit.length && <p className="muted small">
        {t("최근 200건입니다. 보고서의 JSON 내보내기에 전체 기록이 포함됩니다.", "Latest 200 entries. The report’s JSON export includes the complete trail.")}</p>}<div className="scroll" style={{ maxHeight: 520 }}><table className="tbl"><thead><tr><th>{t("시각 (UTC)", "Time (UTC)")}</th><th>{t("행위", "Action")}</th></tr></thead>
        <tbody>{c.audit.map((a: any) => <tr key={a.id}><td className="mono">{fmtTs(a.ts)}</td><td>{a.action}</td></tr>)}</tbody></table></div></Panel>}
    </Page>
  );
}

/* ============================================================== Evidence Center */
export function EvidencePage() {
  const { t } = useT();
  const st = useSt();
  const { c } = useCase();
  const [jid, setJid] = useState<number | null>(null);
  const job = useJob(jid);
  const { data: e } = useApi<any>(st.evId ? `/api/evidence/${st.evId}` : null, [st.evId, job?.status]);
  return (
    <Page id="evidence">
      {!c ? <Panel><Empty title={t("사건을 먼저 여세요", "Open a case first")} action={<a className="btn" href="#/cases">{t("사건 목록", "Cases")}</a>} /></Panel> : <div className="stack">
        <Lens title={t("증거 관계도", "Evidence map")} sub={t("증거 → 분석 작업 → 결과. 노드를 누르면 그 증거를 엽니다.", "Evidence → analysis jobs → results. Click a node to select that evidence.")}>
          <EvidenceGraph c={c} sel={st.evId} onPick={(id) => st.setEvId(id)} />
        </Lens>
        {e ? <div className="grid2">
          <Panel title={e.label} icon={KIND_ICON[e.kind] ?? "file"} right={<Integrity e={e} c={c} />}>
            <KV rows={[[t("경로", "Path"), <span className="mono">{e.path}</span>], [t("형식", "Kind"), `${e.kind}${e.is_device ? t(" · 실제 장치(읽기 전용)", " · device (read-only)") : ""}`],
              [t("크기", "Size"), `${fmtBytes(e.size)} (${e.size?.toLocaleString()} B)`], ["MD5", <span className="mono">{e.md5 ?? "-"}</span>], ["SHA-1", <span className="mono">{e.sha1 ?? "-"}</span>],
              ["SHA-256", <span className="mono">{e.sha256 ?? "-"}</span>], [t("마지막 검증", "Last verified"), <span className="mono">{fmtTs(e.last_verified)}</span>]]} />
            <div className="row" style={{ marginTop: 12 }}>
              <button className="btn" onClick={async () => { const id = (await api(`/api/evidence/${e.id}/verify`, { method: "POST" })).job; setJid(id); st.track(id); st.refresh(); }}><Icon name="refresh" />{t("무결성 재검증", "Re-verify integrity")}</button>
              {(OPEN_IN[e.kind] ?? []).slice(0, 3).map((a) => <a key={a} className="btn ghost" href={`#/pro/${a}`}>{t(...AREA_NAME[a])}</a>)}
            </div>
            <JobBar job={job} />
            {job?.status === "done" && <div className="say" style={{ marginTop: 8 }}><Cat mood={job.result.verify === false ? "lost" : "found"} />
              <div className="bubble">{job.result.verify === undefined ? t("해시를 계산했습니다. 등록 당시 해시가 없어 비교한 값은 없고, 이 해시가 앞으로의 기준입니다.", "Hashes computed. There was no registration hash to compare with; these are the reference from now on.")
                : job.result.verify ? t("세 해시가 모두 등록 당시와 같습니다. 지금까지의 분석은 원본을 바꾸지 않았습니다.", "All three hashes equal the registration values. Analysis so far has not changed the evidence.")
                : t("해시가 다릅니다! 원본이 바뀌었거나 다른 파일입니다. 분석을 멈추고 연속성 기록을 확인하세요.", "Hashes differ! The evidence changed or is a different file. Stop and review the custody record.")}</div></div>}
          </Panel>
          <Panel title={t("증거 관리 연속성 (Chain of Custody)", "Chain of custody")} icon="link">
            <Learn link="c-legal-ethics">{t("누가, 언제, 무엇을 했는지가 끊김 없이 남아 있어야 증거 능력이 유지됩니다.", "An unbroken who/when/what record keeps evidence admissible.")}</Learn>
            <ol style={{ listStyle: "none", margin: 0, padding: 0, position: "relative" }}>
              {e.custody.map((x: any, i: number) => <li key={x.id} style={{ display: "grid", gridTemplateColumns: "18px 1fr", gap: 10, paddingBottom: 12 }}>
                <span style={{ position: "relative" }}><i style={{ position: "absolute", left: 4, top: 4, width: 10, height: 10, borderRadius: 5, background: /verify/.test(x.action) ? "var(--ok)" : /deriv/.test(x.action) ? "var(--sim)" : "var(--amber)" }} />
                  {i < e.custody.length - 1 && <i style={{ position: "absolute", left: 8, top: 16, bottom: -12, width: 2, background: "var(--border)" }} />}</span>
                <div><b>{x.action}</b> <span className="muted small">{x.actor} · <span className="mono">{fmtTs(x.ts)}</span></span>
                  <div className="mono small muted" style={{ overflowWrap: "anywhere" }}>{x.detail}</div></div></li>)}
            </ol>
          </Panel>
        </div> : <Panel><Empty mood="idle" title={t("위 관계도에서 증거를 고르세요", "Pick evidence in the map above")} /></Panel>}
      </div>}
    </Page>
  );
}

/** Evidence → jobs → results, three columns. Derived evidence is linked by its "parent:path" label. */
function EvidenceGraph({ c, sel, onPick }: { c: any; sel: number | null; onPick: (id: number) => void }) {
  const { t } = useT();
  const ev: any[] = c.evidence;
  const jobs: any[] = c.jobs.filter((j: any) => j.params?.evidence_id);
  const H = Math.max(ev.length, jobs.length, 2) * 46 + 20;
  const y = (i: number, n: number) => 20 + (i + 0.5) * ((H - 20) / Math.max(n, 1));
  const ey = useMemo(() => new Map(ev.map((e, i) => [e.id, y(i, ev.length)])), [ev, H]);
  const resultOf = (j: any) => j.status !== "done" || j.gaps ? t(...jobState(j).label) : j.result?.n_files !== undefined ? t(`파일 ${j.result.n_files}개`, `${j.result.n_files} files`)
    : j.result?.candidates ? t(`후보 ${j.result.candidates.length}`, `${j.result.candidates.length} candidates`) : j.result?.verify !== undefined ? (j.result.verify ? t("해시 일치", "hash OK") : t("불일치", "mismatch")) : t("완료", "done");
  if (!ev.length) return <p className="muted">{t("증거가 없습니다.", "No evidence.")}</p>;
  const parentOf = (e: any) => ev.find((p) => p.id !== e.id && e.label?.startsWith(p.label + ":"));
  return <svg viewBox={`0 0 1000 ${H}`} width="100%" style={{ maxHeight: 520 }} role="img" aria-label={t("증거 관계도", "evidence map")}>
    <text x="10" y="14" fontSize="11" fill="#93A1B1">{t("증거", "EVIDENCE")}</text><text x="400" y="14" fontSize="11" fill="#93A1B1">{t("작업", "JOBS")}</text><text x="760" y="14" fontSize="11" fill="#93A1B1">{t("결과", "RESULTS")}</text>
    {jobs.map((j, i) => { const a = ey.get(j.params.evidence_id); if (a === undefined) return null; const b = y(i, jobs.length);
      return <g key={j.id}><path d={`M300 ${a} C350 ${a} 350 ${b} 400 ${b}`} fill="none" stroke={j.params.evidence_id === sel ? "#F2B233" : "#2A3A4C"} strokeWidth="1.6" />
        <path d={`M640 ${b} L760 ${b}`} stroke="#2A3A4C" strokeWidth="1.6" />
        <rect x="400" y={b - 15} width="240" height="30" rx="7" fill="#141E29" stroke={j.status === "failed" ? "#D64545" : "#2A3A4C"} />
        <text x="412" y={b + 4} fontSize="12.5" fill="#DCE4EC">{t(...(JOB_NAMES[j.kind] ?? [j.kind, j.kind]))} #{j.id}</text>
        <rect x="760" y={b - 13} width="230" height="26" rx="13" fill={j.status === "done" && !j.gaps ? "rgba(53,208,186,.12)" : "#141E29"} stroke={j.gaps ? "#F2B233" : j.status === "done" ? "#35D0BA" : "#2A3A4C"} />
        <text x="774" y={b + 4} fontSize="12" fill={j.gaps ? "#F2B233" : j.status === "done" ? "#35D0BA" : "#93A1B1"}>{resultOf(j)}</text></g>; })}
    {ev.map((e) => { const p = parentOf(e); if (!p) return null; const a = ey.get(p.id)!, b = ey.get(e.id)!;
      return <path key={"d" + e.id} d={`M20 ${a} C-10 ${a} -10 ${b} 20 ${b}`} transform="translate(0,0)" fill="none" stroke="#8B5CF6" strokeDasharray="4 3" strokeWidth="1.6" />; })}
    {ev.map((e) => { const yy = ey.get(e.id)!; const on = e.id === sel;
      return <g key={e.id} style={{ cursor: "pointer" }} onClick={() => onPick(e.id)}>
        <rect x="20" y={yy - 17} width="280" height="34" rx="8" fill={on ? "#2D3A2A" : "#141E29"} stroke={on ? "#F2B233" : "#2A3A4C"} strokeWidth={on ? 2 : 1} />
        <circle cx="36" cy={yy} r="5" fill={e.verify_ok ? "#1F9D55" : e.verify_ok === 0 ? "#D64545" : "#7C8AA0"} />
        <text x="50" y={yy + 4} fontSize="12.5" fill="#fff">{(e.label.length > 30 ? e.label.slice(0, 29) + "…" : e.label)}</text>
        <text x="292" y={yy + 4} fontSize="10.5" fill="#93A1B1" textAnchor="end">{e.kind}</text></g>; })}
  </svg>;
}

/* ============================================================== Reports */
export function ReportsPage() {
  const { t } = useT();
  const { c, pending } = useCase();
  const [k, setK] = useState(0);
  if (pending) return <Page id="reports">{null}</Page>;
  if (!c) return <Page id="reports"><Panel><Empty title={t("사건을 먼저 여세요", "Open a case first")} action={<a className="btn" href="#/cases">{t("사건 목록", "Cases")}</a>} /></Panel></Page>;
  const withProv = c.jobs.filter((j: any) => j.provenance);
  return (
    <Page id="reports" actions={<button className="btn ghost" onClick={() => setK(k + 1)}><Icon name="refresh" />{t("미리보기 새로고침", "Refresh preview")}</button>}>
      <div className="grid3" style={{ marginBottom: 14 }}>
        <a className="panel pad" href={`/api/cases/${c.id}/report.html`} target="_blank" style={{ textDecoration: "none", color: "inherit", display: "grid", gap: 4 }}>
          <Icon name="report" size={22} /><b>{t("HTML 보고서", "HTML report")}</b><span className="muted small">{t("새 창에서 열고 인쇄 → PDF로 저장", "Open in a new tab; print → save as PDF")}</span></a>
        <a className="panel pad" href={`/api/cases/${c.id}/export.json`} style={{ textDecoration: "none", color: "inherit", display: "grid", gap: 4 }}>
          <Icon name="download" size={22} /><b>JSON</b><span className="muted small">{t("증거·작업·결과·출처 전체를 기계가 읽는 형식으로", "All evidence, jobs, results and provenance, machine-readable")}</span></a>
        <a className="panel pad" href={`/api/cases/${c.id}/timeline.csv`} style={{ textDecoration: "none", color: "inherit", display: "grid", gap: 4 }}>
          <Icon name="timeline" size={22} /><b>{t("타임라인 CSV", "Timeline CSV")}</b><span className="muted small">{t("스프레드시트·다른 도구로 가져가기", "For spreadsheets and other tools")}</span></a>
      </div>
      <div className="grid2" style={{ gridTemplateColumns: "minmax(0, 1.5fr) minmax(0, 1fr)" }}>
        <Panel title={t("보고서 미리보기", "Report preview")} icon="eye" flush>
          <iframe key={k} title="report" src={`/api/cases/${c.id}/report.html`} style={{ width: "100%", height: 640, border: 0, background: "#fff", borderRadius: "0 0 14px 14px" }} />
        </Panel>
        <Panel title={t("출처 기록 (재현용)", "Provenance (for reproduction)")} icon="terminal" sub={t(`작업 ${withProv.length}개`, `${withProv.length} jobs`)}>
          <p className="muted small" style={{ marginTop: 0 }}>{t("보고서의 모든 결과에는 엔진·버전·명령·입력 해시가 붙습니다. 같은 명령을 다시 실행하면 같은 결과가 나와야 합니다.", "Every result in the report carries engine, version, command and input hash. Re-running the command should give the same result.")}</p>
          {withProv.length > 20 && <p className="muted small">{t("최근 20개만 보입니다. 전체는 보고서에 있습니다.", "The latest 20 are shown; the report has all of them.")}</p>}
          {withProv.slice(0, 20).map((j: any) => <Prov key={j.id} p={j.provenance} label={`#${j.id} ${t(...(JOB_NAMES[j.kind] ?? [j.kind, j.kind]))} — ${j.provenance.engine ?? ""}`} />)}
        </Panel>
      </div>
    </Page>
  );
}
