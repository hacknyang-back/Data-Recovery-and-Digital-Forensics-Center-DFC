import { useEffect, useMemo, useRef, useState } from "react";
import { area } from "../areas";
import { Icon } from "../brand/Icons";
import { Assumptions, fmtBytes, fmtTs, JobBar, Learn, Prov, useApi, useCase, useSt, useSubmit, useT } from "../lib";
import { Empty, Lens, NeedEvidence, Page, Panel, Seg, Stat, Tabs, useDebounced, VTable } from "../ui";

const isPriv = (ip: string) => /^(10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.|127\.|fe80:|::1)/.test(ip);

/* ============================================================== Network */
export function NetworkPage() {
  const { t } = useT();
  const { ev } = useCase("context");
  const evId = ev?.kind === "pcap" ? ev.id : null;
  const { data, error, loading } = useApi<any>(evId ? `/api/evidence/${evId}/network` : null, [evId]);
  const [host, setHost] = useState<string | null>(null);
  const [tab, setTab] = useState<"conv" | "dns" | "http" | "tls">("conv");
  useEffect(() => setHost(null), [evId]);
  const has = (r: any) => !host || [r.a, r.b, r["ip.src"], r["ip.dst"]].some((x) => typeof x === "string" && x.startsWith(host));
  const conv = (data?.conversations ?? []).filter(has);
  const totalProto = (data?.protocols ?? []).reduce((s: number, [, n]: any) => s + n, 0);
  const PCOL = ["#F2B233", "#35D0BA", "#8DB4FF", "#C3A9FF", "#FF8A8A", "#8FB41F", "#93A1B1"];
  return (
    <Page id="network" full>
      <NeedEvidence accepts={area("network")!.accepts} />
      {loading && <p className="muted">{t("TShark로 해석 중…", "Dissecting with TShark…")}</p>}
      {error && <p className="err">{error}</p>}
      {data && <div className="stack">
        <Learn link="c-network">{t("내용이 암호화돼도 DNS 질의와 TLS SNI는 어디에 접속했는지 드러냅니다. 대화(conversation)는 두 주소 사이 패킷의 묶음입니다.",
          "Even with encryption, DNS queries and TLS SNI reveal destinations. A conversation groups packets between two addresses.")}</Learn>
        {(data.limits ?? []).map((x: string) => <p key={x} className="small" style={{ margin: 0 }}><span className="chip warn"><Icon name="info" />{t("빠진 부분", "Not covered")}</span> {x}</p>)}
        <div className="grid4">
          <Stat icon="network" label={t("패킷", "Packets")} value={data.packets.toLocaleString()} />
          <Stat label={t("대화", "Conversations")} value={data.conversations.length} />
          <Stat label={t("호스트", "Hosts")} value={data.graph.nodes.length} sub={t(`외부 ${data.graph.nodes.filter((n: string) => !isPriv(n)).length}`, `${data.graph.nodes.filter((n: string) => !isPriv(n)).length} external`)} tone="var(--danger)" />
          <Stat label={t("DNS · HTTP · TLS", "DNS · HTTP · TLS")} value={`${data.dns.length} · ${data.http.length} · ${data.tls.length}`} />
        </div>
        <div className="grid2" style={{ gridTemplateColumns: "minmax(0, 1.1fr) minmax(0, 1fr)" }}>
          <Lens title={t("연결 그래프", "Connection graph")} sub={t("왼쪽 내부 · 오른쪽 외부 · 선 굵기 = 바이트 · 노드를 누르면 걸러 봅니다", "left internal · right external · width = bytes · click a node to filter")}
            right={host && <button className="chip" onClick={() => setHost(null)}><Icon name="x" />{host}</button>}>
            <NetGraph g={data.graph} sel={host} onPick={setHost} />
          </Lens>
          <Panel title={t("프로토콜", "Protocols")} icon="layers">
            <div style={{ display: "flex", height: 14, borderRadius: 7, overflow: "hidden", marginBottom: 12 }}>
              {data.protocols.map(([p, n]: any, i: number) => <i key={p} title={`${p} ${n}`} style={{ flexGrow: n, background: PCOL[i % PCOL.length] }} />)}</div>
            {data.protocols.slice(0, 10).map(([p, n]: any, i: number) => <div key={p} className="row small" style={{ padding: "3px 0" }}>
              <i style={{ width: 10, height: 10, borderRadius: 3, background: PCOL[i % PCOL.length] }} /><span style={{ flex: 1 }}>{p}</span><span className="mono">{n}</span>
              <span className="muted mono" style={{ width: 52, textAlign: "right" }}>{((n / totalProto) * 100).toFixed(1)}%</span></div>)}
          </Panel>
        </div>
        <Panel flush>
          <div style={{ padding: "10px 14px 0" }}><Tabs tabs={[["conv", t("대화", "Conversations"), conv.length], ["dns", "DNS", data.dns.filter(has).length], ["http", "HTTP", data.http.filter(has).length], ["tls", "TLS SNI", data.tls.filter(has).length]]} on={tab} set={setTab} /></div>
          <div className="scroll" style={{ maxHeight: 520 }}>
            {tab === "conv" && <table className="tbl"><thead><tr><th>A</th><th>B</th><th>{t("프로토콜", "Proto")}</th><th className="num">{t("패킷", "Pkts")}</th><th className="num">{t("바이트", "Bytes")}</th><th>{t("시작 (UTC)", "First (UTC)")}</th></tr></thead>
              <tbody>{conv.map((c: any, i: number) => <tr key={i}><td className="mono">{c.a}</td><td className="mono">{c.b}{!isPriv(String(c.b).split(":")[0]) && <span className="chip bad" style={{ marginLeft: 6 }}>{t("외부", "ext")}</span>}</td>
                <td>{c.proto}</td><td className="num">{c.packets}</td><td className="num">{fmtBytes(c.bytes)}</td><td className="mono">{fmtTs(c.first)}</td></tr>)}</tbody></table>}
            {tab === "dns" && <table className="tbl"><thead><tr><th>UTC</th><th>{t("질의자", "Client")}</th><th>{t("질의 이름", "Query")}</th></tr></thead><tbody>{data.dns.filter(has).map((d: any, i: number) => <tr key={i}><td className="mono">{fmtTs(+d["frame.time_epoch"])}</td><td className="mono">{d["ip.src"]}</td><td><b>{d["dns.qry.name"]}</b></td></tr>)}</tbody></table>}
            {tab === "http" && <table className="tbl"><thead><tr><th>UTC</th><th>{t("흐름", "Flow")}</th><th>{t("요청", "Request")}</th><th>User-Agent</th></tr></thead><tbody>{data.http.filter(has).map((d: any, i: number) => <tr key={i}><td className="mono">{fmtTs(+d["frame.time_epoch"])}</td><td className="mono">{d["ip.src"]} → {d["ip.dst"]}</td>
              <td><b>{d["http.request.method"]}</b> <span className="mono">{d["http.host"]}{d["http.request.uri"]}</span></td><td className="muted small ell">{d["http.user_agent"]}</td></tr>)}</tbody></table>}
            {tab === "tls" && <table className="tbl"><thead><tr><th>{t("클라이언트", "Client")}</th><th>SNI</th></tr></thead><tbody>{data.tls.filter(has).map((d: any, i: number) => <tr key={i}><td className="mono">{d["ip.src"]}</td><td><b>{d["tls.handshake.extensions_server_name"]}</b></td></tr>)}</tbody></table>}
          </div>
        </Panel>
        <Prov p={data.provenance} />
      </div>}
    </Page>
  );
}

function NetGraph({ g, sel, onPick }: { g: { nodes: string[]; edges: any[] }; sel: string | null; onPick: (n: string) => void }) {
  const inn = g.nodes.filter(isPriv), out = g.nodes.filter((n) => !isPriv(n));
  const H = Math.max(inn.length, out.length, 3) * 34 + 30;
  const pos: Record<string, [number, number]> = {};
  inn.forEach((n, i) => (pos[n] = [150, 25 + (i + 0.5) * ((H - 30) / inn.length)]));
  out.forEach((n, i) => (pos[n] = [570, 25 + (i + 0.5) * ((H - 30) / out.length)]));
  const max = Math.max(1, ...g.edges.map((e) => e.bytes));
  const on = (e: any) => !sel || e.from === sel || e.to === sel;
  return <svg viewBox={`0 0 720 ${H}`} width="100%" style={{ maxHeight: 460 }} role="img" aria-label="connection graph">
    <text x="150" y="14" fontSize="11" fill="#93A1B1" textAnchor="middle">INTERNAL</text><text x="570" y="14" fontSize="11" fill="#93A1B1" textAnchor="middle">EXTERNAL</text>
    {g.edges.map((e, i) => { const a = pos[e.from], b = pos[e.to]; if (!a || !b) return null;
      return <path key={i} d={`M${a[0]} ${a[1]} C${(a[0] + b[0]) / 2} ${a[1]} ${(a[0] + b[0]) / 2} ${b[1]} ${b[0]} ${b[1]}`} fill="none"
        stroke={on(e) ? (isPriv(e.from) && isPriv(e.to) ? "#8DB4FF" : "#F2B233") : "#22303F"} strokeWidth={1 + 6 * e.bytes / max} opacity={on(e) ? .75 : .4}><title>{`${e.from} → ${e.to} ${fmtBytes(e.bytes)}`}</title></path>; })}
    {g.nodes.map((n) => { const [x, y] = pos[n]; const left = isPriv(n);
      return <g key={n} style={{ cursor: "pointer" }} onClick={() => onPick(n)}>
        <circle cx={x} cy={y} r={sel === n ? 8 : 6} fill={left ? "#35D0BA" : "#FF8A8A"} stroke={sel === n ? "#F2B233" : "none"} strokeWidth="3" />
        <text x={left ? x - 14 : x + 14} y={y + 4} fontSize="12" textAnchor={left ? "end" : "start"} fill="#DCE4EC" fontFamily="var(--font-mono)">{n}</text></g>; })}
  </svg>;
}

/* ============================================================== Timeline */
const SRC: Record<string, [string, string, string]> = {
  fs: ["#4C78B5", "파일시스템", "File system"], recovery: ["#1F9D55", "복구", "Recovery"], network: ["#D64545", "네트워크", "Network"], windows: ["#2F6FDE", "Windows", "Windows"],
  linux: ["#E07B2E", "Linux", "Linux"], browser: ["#8B5CF6", "브라우저", "Browser"], memory: ["#F2B233", "메모리", "Memory"], metadata: ["#35D0BA", "메타데이터", "Metadata"],
};
const srcCol = (s: string) => SRC[s]?.[0] ?? "#7C8AA0";

export function TimelinePage() {
  const { t, lang } = useT();
  const st = useSt();
  const { c } = useCase();
  const { job, submit, err } = useSubmit(false);  // of the whole case
  const [q, setQ] = useState("");
  const dq = useDebounced(q, 300);
  const hadEvents = useRef<number | null>(null);  // once a case showed events, an empty search result never swaps the search box away
  const LIMIT = 20000;
  const { data, error } = useApi<any[]>(st.caseId ? `/api/cases/${st.caseId}/timeline?q=${encodeURIComponent(dq)}&limit=${LIMIT}` : null, [st.caseId, dq, job?.status, st.bump]);
  if (data?.length) hadEvents.current = st.caseId;
  const [off, setOff] = useState<string[]>([]);
  const [win, setWin] = useState<[number, number] | null>(null);
  const [gap, setGap] = useState(1800);
  const [sel, setSel] = useState<any>(null);
  const all = useMemo(() => (data ?? []).filter((r) => r.ts > 0 && !off.includes(r.source)), [data, off]);
  const before1970 = (data ?? []).filter((r) => r.ts < 0).length;
  const rows = useMemo(() => all.filter((r) => !win || (r.ts >= win[0] && r.ts <= win[1])), [all, win]);
  const sources = useMemo(() => [...new Set((data ?? []).map((r) => r.source))].sort(), [data]);
  // Incident reconstruction: bursts of activity separated by quiet gaps
  const bursts = useMemo(() => {
    const out: any[] = []; let cur: any = null;
    for (const r of rows) {
      if (!cur || r.ts - cur.end > gap) { cur = { start: r.ts, end: r.ts, n: 0, src: {} as Record<string, number>, first: r, tags: new Set<string>() }; out.push(cur); }
      cur.end = r.ts; cur.n++; cur.src[r.source] = (cur.src[r.source] ?? 0) + 1;
      if (/fail|brute|deleted|삭제|실패|suspicious|의심|timestomp|sudo|useradd|download|다운로드/i.test(r.type + r.description)) cur.tags.add(r.type);
    }
    return out.filter((b) => b.n >= 3).sort((a, b) => b.tags.size - a.tags.size || b.n - a.n).slice(0, 8).sort((a, b) => a.start - b.start);
  }, [rows, gap]);
  const timelineable = c?.evidence?.filter((e: any) => ["raw", "e01", "pcap"].includes(e.kind)) ?? [];
  return (
    <Page id="timeline" full actions={<>
      {st.evId && <button className="btn" disabled={job?.status === "running"} onClick={() => submit("timeline", { evidence_id: st.evId })}><Icon name="timeline" />{t("현재 증거로 타임라인 생성", "Build from current evidence")}</button>}
      {st.caseId && <a className="btn ghost" href={`/api/cases/${st.caseId}/timeline.csv`}><Icon name="download" />CSV</a>}</>}>
      {!c ? <NeedEvidence /> : <div className="stack">
        <Learn link="c-timestamps">{t("모든 시각은 UTC로 정규화됩니다. FAT는 로컬 시각을, 전통 syslog는 연도 없이 기록하므로 출처마다 '가정'을 확인하세요. 여러 출처가 같은 시간대에 몰리면 그것이 사건의 한 장면일 가능성이 높습니다.",
          "All times are normalized to UTC. FAT stores local time and classic syslog omits the year, so check each source's assumptions. When several sources cluster in the same window, that is likely one scene of the incident.")}</Learn>
        {err && <p className="err">{err}</p>}
        <JobBar job={job} />
        <Assumptions items={c.jobs.flatMap((j: any) => j.assumptions ?? [])} />
        {before1970 > 0 && <p className="small" style={{ margin: 0 }}><span className="chip warn"><Icon name="alert" />{t(`1970년 이전 시각 ${before1970}개`, `${before1970} times before 1970`)}</span> {t("시간축에는 넣지 않았습니다. 잘못 설정된 시계이거나 조작된 시각일 수 있습니다. CSV와 JSON 내보내기에는 들어 있습니다.", "Left off the axis: a wrong clock or a forged time. They are in the CSV and JSON exports.")}</p>}
        {error && <p className="err" role="alert">{t("타임라인을 읽지 못했습니다", "Could not read the timeline")}: {error}</p>}
        {data?.length === LIMIT && <p className="chip warn" role="status">{t(`처음 ${LIMIT.toLocaleString()}개만 보입니다 — 검색이나 구간으로 좁히세요. CSV·JSON 내보내기는 전체입니다.`, `Showing the first ${LIMIT.toLocaleString()} events — narrow with search. CSV/JSON exports are complete.`)}</p>}
        {!data?.length && !q && !dq && hadEvents.current !== st.caseId ? <Panel><Empty mood="idle" title={t("아직 이벤트가 없습니다", "No events yet")}>
          {t("디스크·PCAP 증거로 타임라인을 생성하거나, Windows·Linux·메모리·브라우저 분석을 실행하면 이벤트가 자동으로 쌓입니다.", "Build a timeline from disk or PCAP evidence, or run Windows/Linux/Memory/Browser analysis; events accumulate automatically.")}
          {timelineable.length > 0 && <div className="row" style={{ justifyContent: "center", marginTop: 10 }}>{timelineable.map((e: any) => <button key={e.id} className="btn ghost small" onClick={() => { st.setEvId(e.id); submit("timeline", { evidence_id: e.id }); }}>{e.label}</button>)}</div>}
        </Empty></Panel> : <>
          <div className="row">
            {sources.map((s) => <button key={s} className={`chip ${off.includes(s) ? "outline" : ""}`} aria-pressed={!off.includes(s)} onClick={() => setOff(off.includes(s) ? off.filter((x) => x !== s) : [...off, s])}
              style={off.includes(s) ? undefined : { background: `color-mix(in srgb, ${srcCol(s)} 18%, transparent)`, color: "var(--text)" }}>
              <i style={{ width: 9, height: 9, borderRadius: 2, background: srcCol(s) }} />{SRC[s] ? (lang === "ko" ? SRC[s][1] : SRC[s][2]) : s}</button>)}
            <span className="spacer" />
            <input className="in" style={{ width: 240 }} aria-label={t("설명 검색", "search")} placeholder={t("설명 검색", "Search descriptions")} value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
          <Lens title={t("시간축", "Time axis")} sub={win ? `${fmtTs(win[0])} — ${fmtTs(win[1])}` : t("드래그해서 구간을 고르면 아래 목록이 그 구간만 보여 줍니다", "Drag to select a window; the list below follows it")}
            right={win && <button className="chip" onClick={() => setWin(null)}><Icon name="x" />{t("전체 구간", "Full range")}</button>}>
            <Swimlanes rows={all} sources={sources.filter((s) => !off.includes(s))} win={win} setWin={setWin} bursts={bursts} />
          </Lens>
          <div className="grid2" style={{ gridTemplateColumns: "minmax(0, 1fr) minmax(0, 1.6fr)" }}>
            <Panel title={t("사건 재구성: 활동 묶음", "Reconstruction: activity bursts")} icon="flag"
              right={<Seg label="gap" opts={[[300, "5m"], [1800, "30m"], [7200, "2h"], [86400, "1d"]]} on={gap} set={setGap} />}>
              <p className="muted small" style={{ marginTop: 0 }}>{t("조용한 간격으로 나뉜 활동 구간입니다. 의심 키워드가 많은 구간부터 고르되 시간 순으로 보여 줍니다.", "Activity separated by quiet gaps; the most suspicious ones are picked, shown in time order.")}</p>
              <ol style={{ listStyle: "none", margin: 0, padding: 0 }}>
                {bursts.map((b, i) => <li key={i}><button onClick={() => setWin([b.start - 1, b.end + 1])} className="panel pad" style={{ width: "100%", textAlign: "left", cursor: "pointer", marginBottom: 8, display: "grid", gap: 4 }}>
                  <div className="row" style={{ justifyContent: "space-between" }}><b className="mono" style={{ fontSize: 12.5 }}>{fmtTs(b.start)}</b><span className="chip">{b.n} {t("이벤트", "events")}</span></div>
                  <div style={{ display: "flex", height: 6, borderRadius: 3, overflow: "hidden" }}>{Object.entries(b.src).map(([s, n]: any) => <i key={s} style={{ flexGrow: n, background: srcCol(s) }} />)}</div>
                  <span className="small muted">{t("지속", "lasts")} {Math.round((b.end - b.start) / 60)}{t("분", " min")} · {Object.keys(b.src).join(", ")}</span>
                  {b.tags.size > 0 && <div className="row" style={{ gap: 4 }}>{[...b.tags].slice(0, 4).map((x: any) => <span key={x} className="chip warn">{x}</span>)}</div>}
                  <span className="small ell" style={{ maxWidth: "100%" }}>{b.first.description}</span></button></li>)}
                {!bursts.length && <p className="muted">{t("뚜렷한 활동 묶음이 없습니다.", "No distinct bursts.")}</p>}
              </ol>
            </Panel>
            <Panel title={t("이벤트", "Events")} icon="timeline" sub={`${rows.length.toLocaleString()}`} flush>
              <VTable rows={rows} height={560} selected={(r) => r === sel} onRow={(r) => setSel(r)}
                cols={[
                  { h: "UTC", w: "150px", r: (r) => <span className="mono">{fmtTs(r.ts)}</span> },
                  { h: t("출처", "Source"), w: "96px", r: (r) => <span style={{ display: "inline-flex", gap: 6, alignItems: "center" }}><i style={{ width: 8, height: 8, borderRadius: 2, background: srcCol(r.source) }} />{r.source}</span> },
                  { h: t("유형", "Type"), w: "120px", r: (r) => r.type },
                  { h: t("설명", "Description"), w: "minmax(0,1fr)", r: (r) => <span title={r.description}>{r.description}</span> },
                ]} empty={<p className="muted" style={{ padding: 16 }}>{t("조건에 맞는 이벤트가 없습니다.", "No events match.")}</p>} />
              {sel && <div style={{ padding: 14, borderTop: "1px solid var(--border)" }}>
                <div className="row" style={{ marginBottom: 6 }}><b className="mono">{fmtTs(sel.ts)}</b><span className="chip">{sel.source}</span><span className="chip outline">{sel.type}</span><span className="spacer" />
                  {sel.evidence_id && <a className="btn ghost small" href="#/pro/evidence" onClick={() => st.setEvId(sel.evidence_id)}><Icon name="evidence" />{sel.evidence_label ?? `#${sel.evidence_id}`}</a>}</div>
                <p style={{ margin: 0, overflowWrap: "anywhere" }}>{sel.description}</p>
                {sel.ref && <p className="mono small muted" style={{ margin: "6px 0 0", overflowWrap: "anywhere" }}>ref: {sel.ref}</p>}
              </div>}
            </Panel>
          </div>
        </>}
      </div>}
    </Page>
  );
}

function Swimlanes({ rows, sources, win, setWin, bursts }: { rows: any[]; sources: string[]; win: [number, number] | null; setWin: (w: [number, number] | null) => void; bursts: any[] }) {
  const { lang } = useT();
  const ref = useRef<SVGSVGElement>(null);
  const [drag, setDrag] = useState<[number, number] | null>(null);
  const W = 1000, L = 96, lane = 26, H = sources.length * lane + 26;
  const [t0, t1] = rows.length ? [rows[0].ts, rows[rows.length - 1].ts] : [0, 1];
  const span = Math.max(1, t1 - t0);
  const X = (ts: number) => L + ((ts - t0) / span) * (W - L - 8);
  const T = (x: number) => t0 + ((x - L) / (W - L - 8)) * span;
  // one shape per source, and one mark for all events of the same place: 20,000 events were 20,000 elements
  const bars = useMemo(() => {
    const at = new Map<string, Set<number>>();
    for (const r of rows) {
      const k = `${!win || (r.ts >= win[0] && r.ts <= win[1]) ? 1 : 0}${r.source}`;
      if (!at.has(k)) at.set(k, new Set());
      at.get(k)!.add(Math.round(X(r.ts) * 2) / 2 - 1);
    }
    return [...at].flatMap(([k, xs]) => { const s = k.slice(1), li = sources.indexOf(s);
      return li < 0 ? [] : [[s, k[0] === "1", [...xs].map((x) => `M${x} ${li * lane + 6}h2v${lane - 10}h-2z`).join("")] as [string, boolean, string]]; });
  }, [rows, sources.join(), win]);
  const px = (e: React.PointerEvent) => { const r = ref.current!.getBoundingClientRect(); return Math.max(L, Math.min(W - 8, ((e.clientX - r.left) / r.width) * W)); };
  const ticks = 6;
  return <svg ref={ref} viewBox={`0 0 ${W} ${H}`} width="100%" style={{ display: "block", touchAction: "none", cursor: "crosshair" }} role="img" aria-label="timeline swimlanes"
    onPointerDown={(e) => { const x = px(e); setDrag([x, x]); (e.target as Element).setPointerCapture?.(e.pointerId); }}
    onPointerMove={(e) => drag && setDrag([drag[0], px(e)])}
    onPointerUp={() => { if (drag && Math.abs(drag[1] - drag[0]) > 4) setWin([T(Math.min(...drag)), T(Math.max(...drag))]); setDrag(null); }}>
    {sources.map((s, i) => <g key={s}>
      <rect x={L} y={i * lane + 4} width={W - L - 8} height={lane - 6} rx="4" fill="#111B26" />
      <text x={L - 8} y={i * lane + lane / 2 + 5} fontSize="12" textAnchor="end" fill="#DCE4EC">{SRC[s] ? (lang === "ko" ? SRC[s][1] : SRC[s][2]) : s}</text>
    </g>)}
    {bursts.map((b, i) => <rect key={i} x={X(b.start) - 2} y={0} width={Math.max(4, X(b.end) - X(b.start) + 4)} height={sources.length * lane + 2} fill="rgba(242,178,51,.10)" stroke="rgba(242,178,51,.45)" strokeDasharray="3 3" />)}
    {bars.map(([s, near, d]) => <path key={s + near} d={d} fill={srcCol(s)} opacity={near ? .85 : .2} />)}
    {win && <rect x={X(win[0])} y={0} width={Math.max(2, X(win[1]) - X(win[0]))} height={sources.length * lane + 2} fill="none" stroke="#F2B233" strokeWidth="2" />}
    {drag && <rect x={Math.min(...drag)} y={0} width={Math.abs(drag[1] - drag[0])} height={sources.length * lane + 2} fill="rgba(242,178,51,.18)" stroke="#F2B233" />}
    {Array.from({ length: ticks + 1 }, (_, i) => { const ts = t0 + (span * i) / ticks; return <text key={i} x={X(ts)} y={H - 4} fontSize="10.5" fill="#93A1B1" textAnchor={i === 0 ? "start" : i === ticks ? "end" : "middle"} fontFamily="var(--font-mono)">
      {span > 3 * 86400 ? fmtTs(ts).slice(0, 10) : fmtTs(ts).slice(5, 16)}</text>; })}
  </svg>;
}
