import { useEffect, useMemo, useState } from "react";
import { area } from "../areas";
import { Cat } from "../brand/Cat";
import { Icon } from "../brand/Icons";
import { api, Assumptions, CopyAnew, CopyNotes, fmtBytes, fmtTs, JobBar, Learn, useApi, useCase, useEngines, usePlatform, useSubmit, useT } from "../lib";
import { Drawer, Empty, Grade, GRADE_TEXT, KV, Lens, NeedEvidence, Page, Panel, Pic, Seg, Split, Stat, useDebounced, VGrid, VTable } from "../ui";
import { BlockMap, HexView, MapLegend, PartitionBar, RecoverMeter, SectorMap, useBlockMap, ZoomToggle } from "../viz";

/** Current evidence + its file systems; picks the first readable one. */
function useFs() {
  const { ev } = useCase("context");
  const evId = ev && ["raw", "e01"].includes(ev.kind) ? ev.id : null;
  const fs = useApi<any>(evId ? `/api/evidence/${evId}/fs` : null, [evId]);
  const offsets = (fs.data?.filesystems ?? []).filter((f: any) => f.fs);
  const [off, setOff] = useState<number | null>(null);
  useEffect(() => setOff(offsets[0]?.offset ?? null), [fs.data]);
  return { fs, offsets, off, setOff, evId, ev };
}

function FsPick({ offsets, off, setOff }: any) {
  const { t } = useT();
  if (!offsets.length) return <span className="chip warn"><Icon name="alert" />{t("열 수 있는 파일시스템 없음", "No readable file system")} · <a href="#/pro/partition">{t("파티션 복구", "Partition Recovery")}</a></span>;
  if (offsets.length === 1) return <span className="chip outline"><Icon name="layers" />{offsets[0].fs} @ {offsets[0].offset}</span>;
  return <Seg label="file system" opts={offsets.map((f: any) => [f.offset, `${f.fs} @${f.offset}`])} on={off} set={setOff} />;
}

const contentUrl = (eid: number, off: number, inode: number) => `/api/evidence/${eid}/content?offset=${off}&inode=${inode}`;
const fileUrl = (p: string) => `/api/files?path=${encodeURIComponent(p)}`;
const IMG = /\.(jpe?g|png|gif|bmp|webp)$/i;

/* ============================================================== Disk Explorer */
/** FAT keeps bare local time: the same card read on a PC in another zone shows other times. */
function FatTimeNote({ fs }: { fs?: string | null }) {
  const { timezone } = usePlatform();
  if (!fs?.includes("FAT") || !timezone) return null;
  return <Assumptions items={[{ ko: `FAT에는 시간대가 기록되지 않습니다. 이 PC의 시간대(${timezone}) 시각으로 보고 UTC로 바꿨습니다. 기록한 기기의 시간대가 다르면 그만큼 어긋납니다.`,
    en: `FAT records no time zone. Times were read as this PC's zone (${timezone}) and converted to UTC; they are off by the difference if the recording device used another zone.` }]} />;
}

export function DiskPage() {
  const { t, tt } = useT();
  const { fs, offsets, off, setOff, evId, ev } = useFs();
  const tri = useApi<any>(evId ? `/api/evidence/${evId}/triage` : null, [evId]);
  const map = useBlockMap(evId, off, 2048);
  const files = useApi<any[]>(evId && off != null ? `/api/evidence/${evId}/files?offset=${off}` : null, [evId, off]);
  const [q, setQ] = useState("");
  const dq = useDebounced(q);
  const [sel, setSel] = useState<any>(null);
  const [range, setRange] = useState<[number, number] | null>(null);
  useEffect(() => { setSel(null); setRange(null); }, [evId, off]);
  const runsOf = useMemo(() => {
    const m = new Map<number, number[][]>();
    for (const f of map.data?.files ?? []) m.set(f.inode, f.runs);
    for (const f of map.data?.deleted ?? []) m.set(f.inode, f.runs);
    return m;
  }, [map.data]);
  const inRange = (inode: number) => !range || (runsOf.get(inode) ?? []).some(([a, l]) => a <= range[1] && a + l - 1 >= range[0]);
  const [sort, setSort] = useState<{ key: string; dir: number } | null>(null);
  const column = (key: string, title: string) => <button className="file-sort"
    onClick={() => setSort({ key, dir: sort?.key === key ? -sort.dir : 1 })}>{title}{sort?.key === key ? (sort.dir > 0 ? " ↑" : " ↓") : ""}</button>;
  const shown = useMemo(() => {
    const term = dq.toLowerCase();
    const rows = files.data ?? [];
    const matches = term || range ? rows.filter((f) => (!term || f.path.toLowerCase().includes(term)) && inRange(f.inode)) : rows;
    if (!sort) return matches;
    const { key, dir } = sort;
    return [...matches].sort((a, b) => a[key] > b[key] ? dir : a[key] < b[key] ? -dir : 0);
  }, [files.data, dq, range, runsOf, sort]);
  const d = fs.data;
  const fsInfo = offsets.find((f: any) => f.offset === off);
  const counts = useMemo(() => ({ files: (files.data ?? []).filter((f) => f.type === "file" && !f.deleted).length,
    dirs: (files.data ?? []).filter((f) => f.type === "dir").length, del: (files.data ?? []).filter((f) => f.deleted).length }), [files.data]);
  return (
    <Page id="disk" full actions={evId && <a className="btn ghost" href="#/pro/hex"><Icon name="hex" />{t("Hex로 구조 보기", "Inspect in Hex")}</a>}>
      <NeedEvidence accepts={area("disk")!.accepts} />
      {fs.error && <p className="err">{fs.error}</p>}
      {d && !d.pcap && <div className="stack">
        <Learn link="c-filesystems">{t("파일시스템은 디스크를 같은 크기의 블록(클러스터)으로 나누고, 어느 블록이 어느 파일의 것인지 메타데이터에 기록합니다. 삭제하면 기록만 '비어 있음'으로 바뀌고, 데이터는 다른 파일이 그 블록을 쓸 때까지 남습니다.",
          "A file system splits the disk into equal blocks (clusters) and records which blocks belong to which file. Deleting only marks the record as free; the data stays until another file reuses those blocks.")}</Learn>
        <FatTimeNote fs={fsInfo?.fs} />
        <Lens title={t("디스크 렌즈", "Disk lens")} sub={`${d.volume.scheme ?? t("파티션 테이블 없음", "no partition table")} · ${fmtBytes(d.size)} · ${d.volume.partitions.length} ${t("영역", "regions")}`}
          right={<FsPick offsets={offsets} off={off} setOff={setOff} />}>
          <PartitionBar size={d.size} parts={d.volume.partitions} bs={d.volume.block_size} current={off} onPick={setOff} />
          {map.loading && <p className="muted small"><Cat mood="scan" size={28} /> {t("블록 할당 상태를 읽는 중…", "Reading block allocation…")}</p>}
          {map.error && <p className="small" style={{ color: "#FF9B9B" }}>{map.error}</p>}
          {map.data && <div style={{ marginTop: 14 }}>
            <div className="row small" style={{ marginBottom: 8, color: "var(--lens-text-2)" }}>
              <ZoomToggle m={map} /><b style={{ color: "#fff" }}>{fsInfo?.fs}</b>{map.data.block_size} B × {map.data.block_count.toLocaleString()} {t("블록", "blocks")} · {t("칸당", "per cell")} {map.data.blocks_per_cell} {t("블록", "blocks")}
              <span className="spacer" />{range ? <button className="chip" onClick={() => setRange(null)}><Icon name="x" />{t(`블록 ${range[0]}–${range[1]} 필터 해제`, `clear blocks ${range[0]}–${range[1]}`)}</button>
                : <span>{t("칸을 누르면 그 블록을 쓰는 파일만 봅니다", "Click a cell to list the files using it")}</span>}
            </div>
            <BlockMap map={map.data} cols={map.data.cells.length > 1024 ? 96 : 64} highlight={sel ? runsOf.get(sel.inode) : null} onCell={(a, b) => setRange([a, b])} />
            <MapLegend map={map.data} />
            <p className="small" style={{ margin: "8px 0 0", color: "var(--lens-text-2)" }}>{t("출처", "Source")}: {map.data.source}</p>
          </div>}
        </Lens>
        <div className="grid4">
          <Stat icon="file" label={t("파일", "Files")} value={counts.files.toLocaleString()} sub={`${counts.dirs} ${t("폴더", "folders")}`} />
          <Stat icon="undelete" label={t("삭제 항목", "Deleted entries")} value={counts.del} tone="var(--gC)" sub={<a href="#/pro/deleted">{t("복구 가능성 보기", "See recoverability")}</a>} />
          <Stat icon="disk" label={t("파일시스템", "File systems")} value={offsets.length} sub={d.filesystems.map((f: any) => f.fs ?? "?").join(", ")} />
          <Stat icon="lock" label={t("증거 접근", "Evidence access")} value={t("읽기 전용", "Read-only")} tone="var(--amber)" sub={ev?.verify_ok === 0 ? t("해시 불일치", "Hash mismatch") : ev?.sha256 ? t("SHA-256 기록됨", "SHA-256 recorded") : t("해시 미확인", "Hash pending")} />
        </div>
        {files.error && <p role="alert" className="err">{files.error} <button className="btn small" onClick={files.reload}>{t("다시 시도", "Retry")}</button></p>}
        <Split id="disk" init={[640]}>
          <Panel title={t("파일", "Files")} icon="folder" sub={`${shown.length.toLocaleString()} / ${(files.data ?? []).length.toLocaleString()}`}
            right={<input className="in" type="search" style={{ width: 190, maxWidth: "100%" }} aria-label={t("경로 필터", "Filter path")} placeholder={t("경로 필터", "Filter path")} value={q} onChange={(e) => setQ(e.target.value)} />} flush>
            <VTable rows={shown} anchor={sel} height="100%" selected={(f) => f === sel} onRow={(f) => setSel(f)}
              cols={[
                { h: column("path", t("경로", "Path")), w: "minmax(0,1fr)", r: (f) => <span title={f.path}><Icon name={f.type === "dir" ? "folder" : "file"} size={14} />{f.path}</span> },
                { h: column("size", t("크기", "Size")), w: "min(80px,20%)", cls: "num", r: (f) => (f.type === "dir" ? "" : fmtBytes(f.size)) },
                { h: column("mtime", t("수정 (UTC)", "Modified (UTC)")), w: "min(150px,26%)", r: (f) => <span className="mono">{fmtTs(f.mtime)}</span> },
                { h: "", w: "64px", r: (f) => f.deleted && <span className="chip bad">{t("삭제", "del")}</span> },
              ]}
              empty={<p className="muted" style={{ padding: 16 }}>{files.loading ? t("읽는 중…", "Reading…") : t("일치하는 파일이 없습니다.", "No matching files.")}</p>} />
          </Panel>
          <div className="stack" style={{ overflow: "auto" }}>
            {sel ? <Inspector key={JSON.stringify([evId, off, sel.inode, sel.path])} f={sel} evId={evId!} off={off!} runs={runsOf.get(sel.inode)} bs={map.data?.block_size} />
              : <Panel title={t("복구 판단 지원", "What to do first")} icon="bulb">
                <ul style={{ margin: "0 0 10px", paddingLeft: 18 }}>{tri.data?.facts.map((f: any, i: number) => <li key={i}>{tt(f)}</li>)}</ul>
                <div className="stack" style={{ gap: 8 }}>{tri.data?.steps.map((s: any, i: number) => <a key={i} className="panel pad" style={{ textDecoration: "none", color: "inherit", display: "flex", gap: 10, alignItems: "center" }}
                  href={`#/pro/${s.do === "partition_scan" ? "partition" : s.do === "carve" ? "carving" : s.do}`}>
                  <span className="chip amber">{i + 1}</span><span><b>{s.do}</b><br /><span className="muted small">{tt(s.why)}</span></span><Icon name="chev" size={16} /></a>)}</div>
                <p className="muted small" style={{ marginTop: 12 }}>{t("파일을 고르면 메타데이터·블록 위치·미리보기가 여기에 나옵니다.", "Pick a file to see its metadata, block location and preview here.")}</p>
              </Panel>}
          </div>
        </Split>
      </div>}
    </Page>
  );
}

function Inspector({ f, evId, off, runs, bs }: { f: any; evId: number; off: number; runs?: number[][]; bs?: number }) {
  const { t } = useT();
  const [hex, setHex] = useState<string | null>(null);
  useEffect(() => {
    setHex(null);
    if (f.type !== "file" || !f.inode || IMG.test(f.name)) return;
    const request = new AbortController();
    fetch(contentUrl(evId, off, f.inode) + "&preview=true", { signal: request.signal })
      .then((r) => r.ok ? r.arrayBuffer() : Promise.reject())
      .then((b) => { if (!request.signal.aborted) setHex([...new Uint8Array(b)].map((x) => x.toString(16).padStart(2, "0")).join("")); })
      .catch(() => { if (!request.signal.aborted) setHex(""); });
    return () => request.abort();
  }, [f, evId, off]);
  return <>
    <Panel title={f.name || f.path} icon={f.type === "dir" ? "folder" : "file"} right={f.deleted ? <span className="chip bad">{t("삭제됨", "deleted")}</span> : <span className="chip ok">{t("사용 중", "allocated")}</span>}>
      <KV rows={[[t("경로", "Path"), <span className="mono full-path">{f.path}</span>], ["inode / MFT", f.inode], [t("크기", "Size"), `${fmtBytes(f.size)} (${f.size?.toLocaleString()} B)`],
        [t("수정 M", "Modified M"), <span className="mono">{fmtTs(f.mtime)}</span>], [t("접근 A", "Accessed A"), <span className="mono">{fmtTs(f.atime)}</span>],
        [t("변경 C", "Changed C"), <span className="mono">{fmtTs(f.ctime)}</span>], [t("생성 B", "Born B"), <span className="mono">{fmtTs(f.crtime)}</span>],
        [t("블록 위치", "Block runs"), runs?.length ? <span className="mono">{runs.slice(0, 8).map(([a, l]) => (l > 1 ? `${a}–${a + l - 1}` : `${a}`)).join(", ")}{runs.length > 8 ? " …" : ""}</span>
          : f.type === "file" ? t("없음(상주 데이터이거나 빈 파일)", "none (resident or empty)") : undefined],
        [t("디스크 위치", "Disk offset"), runs?.length && bs ? <a className="mono" href="#/pro/hex" onClick={() => sessionStorage.setItem("dfc.hexgo", String(off + runs[0][0] * bs))}>{(off + runs[0][0] * bs).toLocaleString()} → Hex</a> : undefined]]} />
      {f.type === "file" && f.inode && <div className="row" style={{ marginTop: 12 }}>
        <a className="btn ghost small" href={contentUrl(evId, off, f.inode)} download={f.size > 20 * 1048576 ? f.name + ".first-20MiB.bin" : f.name}>
          <Icon name="download" />{f.size > 20 * 1048576 ? t("앞 20MiB만 저장", "Save first 20 MiB only") : t("내보내기(사본)", "Export copy")}</a>
        {f.deleted && <a className="btn small" href="#/pro/deleted"><Icon name="undelete" />{t("복구 화면에서 보기", "Open in recovery")}</a>}
      </div>}
    </Panel>
    {f.type === "file" && f.inode && IMG.test(f.name) && <Lens title={t("미리보기", "Preview")}><img src={contentUrl(evId, off, f.inode)} alt={f.name} style={{ maxWidth: "100%", maxHeight: 320, display: "block", margin: "auto" }} /></Lens>}
    {hex === "" && <p role="status" className="muted">{f.size ? t("미리보기를 읽을 수 없습니다.", "Preview unavailable.") : t("빈 파일", "Empty file")}</p>}
    {hex && <Lens title={t("처음 256바이트", "First 256 bytes")}><HexView hex={hex} offset={0} /></Lens>}
  </>;
}

/* ============================================================== Deleted Recovery */
export function DeletedPage() {
  const { t } = useT();
  const { offsets, off, setOff, evId } = useFs();
  const del = useApi<any[]>(evId && off != null ? `/api/evidence/${evId}/deleted?offset=${off}` : null, [evId, off]);
  const map = useBlockMap(evId, off, 1024);
  const [sel, setSel] = useState<Set<number>>(new Set());
  const [gf, setGf] = useState<string[]>(["A", "B", "C", "D"]);
  const [cur, setCur] = useState<any>(null);
  const [open, setOpen] = useState<any>(null);
  const { job: latest, submit, err } = useSubmit();
  const job = latest?.params?.offset === off ? latest : null;
  useEffect(() => setOpen(null), [evId, off]);
  useEffect(() => { setSel(new Set((del.data ?? []).filter((d) => d.grade === "A" && d.inode).map((d) => d.inode))); setCur(null); }, [del.data]);
  const toggle = (i: number) => { const s = new Set(sel); s.has(i) ? s.delete(i) : s.add(i); setSel(s); };
  const byG = useMemo(() => Object.fromEntries(["A", "B", "C", "D"].map((g) => [g, (del.data ?? []).filter((d) => d.grade === g)])), [del.data]);
  const rows = useMemo(() => (del.data ?? []).filter((d) => gf.includes(d.grade)), [del.data, gf]);
  const total = del.data?.length ?? 0;
  return (
    <Page id="deleted" full>
      <NeedEvidence accepts={area("deleted")!.accepts} />
      {evId && <div className="stack">
        <Learn link="c-deletion">{t("등급은 추측이 아니라 근거입니다: 그 파일이 쓰던 블록이 지금도 비어 있는지(파일시스템 할당 상태), 그리고 그 블록을 읽었을 때 파일 형식 구조가 맞는지(헤더·구조 검증)로 판정합니다.",
          "A grade is evidence, not a guess: are the file's former blocks still free (allocation state), and does reading them give a valid file structure (header and structure checks)?")}</Learn>
        <div className="row"><FsPick offsets={offsets} off={off} setOff={setOff} /><span className="spacer" />
          {del.loading && <span className="muted small"><Cat mood="scan" size={26} /> {t("메타데이터와 블록 상태 대조 중…", "Matching metadata to block state…")}</span>}</div>
        {del.error && <p className="err">{del.error}</p>}
        <FatTimeNote fs={offsets.find((f: any) => f.offset === off)?.fs} />
        {del.data && <>
          <div className="grid4">{["A", "B", "C", "D"].map((g) => {
            const on = gf.includes(g);
            return <button key={g} className="panel stat" aria-pressed={on} onClick={() => setGf(on ? gf.filter((x) => x !== g) : [...gf, g])}
              style={{ textAlign: "left", cursor: "pointer", opacity: on ? 1 : .5, boxShadow: on ? `inset 3px 0 0 var(--g${g})` : undefined, border: "1px solid var(--border)" }}>
              <small><Grade g={g} />{t(GRADE_TEXT[g][0], GRADE_TEXT[g][1])}</small>
              <b>{byG[g].length}</b><span>{t(GRADE_TEXT[g][2], GRADE_TEXT[g][3])}</span>
              <div className="meter" style={{ marginTop: 6 }}><i style={{ width: `${total ? (byG[g].length / total) * 100 : 0}%`, background: `var(--g${g})` }} /></div>
            </button>; })}</div>
          {map.data && <Lens title={t("삭제 파일이 있던 자리", "Where deleted files lived")} sub={t("칸 색 = 그 자리에 있던 삭제 파일의 등급 · 빨간 사선 = 이미 다른 파일이 덮어씀", "cell colour = grade of the deleted file there · red slash = already overwritten")} right={<ZoomToggle m={map} />}>
            <BlockMap map={map.data} cols={64} highlight={cur?.runs} />
            <MapLegend map={map.data} />
          </Lens>}
          <Split id="deleted" init={[720]}>
            <Panel title={t("삭제 항목", "Deleted entries")} icon="undelete" sub={`${rows.length} / ${total}`} flush
              right={<span className="row"><button className="btn ghost small" onClick={() => setSel(new Set(rows.filter((d) => d.inode).map((d) => d.inode)))}>{t("보이는 항목 모두 선택", "Select visible")}</button>
                <button className="btn ghost small" onClick={() => setSel(new Set())}>{t("선택 해제", "Clear")}</button></span>}>
              <VTable rows={rows} anchor={cur} height="100%" rowH={44} selected={(d) => d === cur} onRow={(d) => setCur(d)}
                cols={[
                  { h: "", w: "28px", r: (d) => <input type="checkbox" aria-label={t("복구 대상", "recover")} disabled={!d.inode} checked={sel.has(d.inode)} onClick={(e) => e.stopPropagation()} onChange={() => toggle(d.inode)} /> },
                  { h: t("등급", "Grade"), w: "48px", r: (d) => <Grade g={d.grade} /> },
                  { h: t("원래 경로", "Original path"), w: "minmax(0,1fr)", r: (d) => <span title={d.path}>{d.path}</span> },
                  { h: t("남은 블록", "Blocks left"), w: "min(120px,21%)", r: (d) => <div style={{ display: "grid", gap: 3 }}><RecoverMeter blocks={d.blocks} reallocated={d.reallocated} grade={d.grade} />
                    <span className="small muted mono">{d.blocks ? `${d.blocks - d.reallocated}/${d.blocks}` : "—"}</span></div> },
                  { h: t("크기", "Size"), w: "min(76px,17%)", cls: "num", r: (d) => fmtBytes(d.size) },
                ]}
                empty={<Empty mood="lost" title={t("삭제 항목이 없습니다", "No deleted entries")}>{t("메타데이터가 남지 않았을 수 있습니다. 미할당 영역을 카빙해 보세요.", "Metadata may be gone. Try carving unallocated space.")} <a href="#/pro/carving">{t("카빙", "Carving")}</a></Empty>} />
            </Panel>
            <div className="stack" style={{ overflow: "auto" }}>
              {cur ? <Panel title={<><Grade g={cur.grade} lg /> <span style={{ marginLeft: 6 }}>{cur.name}</span></>}>
                <p style={{ margin: "0 0 10px" }}><b>{t(GRADE_TEXT[cur.grade][0], GRADE_TEXT[cur.grade][1])}</b> — {t(GRADE_TEXT[cur.grade][2], GRADE_TEXT[cur.grade][3])}</p>
                <h4 style={{ fontSize: 13, margin: "12px 0 6px" }}>{t("판정 근거 (엔진 결과)", "Why (engine findings)")}</h4>
                <ul style={{ margin: 0, paddingLeft: 18 }}>{cur.reasons.map((r: string, i: number) => <li key={i} style={{ marginBottom: 4 }}>{r}</li>)}</ul>
                <div style={{ margin: "14px 0" }}><KV rows={[[t("경로", "Path"), <span className="mono full-path">{cur.path}</span>], ["inode", cur.inode], [t("크기", "Size"), fmtBytes(cur.size)],
                  [t("수정 (UTC)", "Modified"), <span className="mono">{fmtTs(cur.mtime)}</span>], [t("블록", "Blocks"), cur.blocks ? `${cur.blocks} (${t("재할당", "reallocated")} ${cur.reallocated})` : "—"],
                  [t("블록 위치", "Runs"), cur.runs?.length ? <span className="mono">{cur.runs.slice(0, 6).map(([a, l]: number[]) => (l > 1 ? `${a}–${a + l - 1}` : a)).join(", ")}</span> : undefined]]} /></div>
                <div className="row">
                  {cur.inode && <button className={`btn ${sel.has(cur.inode) ? "ghost" : ""} small`} onClick={() => toggle(cur.inode)}><Icon name={sel.has(cur.inode) ? "x" : "plus"} />{sel.has(cur.inode) ? t("복구 대상에서 빼기", "Remove from selection") : t("복구 대상에 넣기", "Add to selection")}</button>}
                  {cur.inode && cur.grade !== "D" && <a className="btn ghost small" href={contentUrl(evId, off!, cur.inode)} target="_blank"><Icon name="eye" />{t("예상 내용 보기", "Preview predicted bytes")}</a>}
                  {cur.grade === "D" && <a className="btn ghost small" href="#/pro/carving"><Icon name="carve" />{t("카빙으로 찾기", "Find by carving")}</a>}
                </div>
              </Panel> : <Panel><Empty mood="idle" title={t("항목을 고르세요", "Pick an entry")}>{t("등급의 근거와 블록 위치를 보여 주고, 맵에서 그 자리를 표시합니다.", "See the reasons for its grade and where its blocks are on the map.")}</Empty></Panel>}
            </div>
          </Split>
          <Panel>
            <div className="row">
              <button className="btn" disabled={!sel.size || del.loading || job?.status === "queued" || job?.status === "running"} onClick={() => submit("recover_deleted", { evidence_id: evId, offset: off, inodes: [...sel] })}><Icon name="undelete" />{t(`선택한 ${sel.size}개 복구`, `Recover ${sel.size} selected`)}</button>
              <span className="muted small"><Icon name="lock" size={13} /> {t("결과는 사건 폴더에 저장됩니다. 원본 장치를 저장 위치로 지정하면 거부됩니다.", "Results go to the case folder. Saving onto the source device is refused.")}</span>
            </div>
            {err && <p className="err">{err}</p>}
            <JobBar job={job} />
            {job?.status === "done" && <Results files={job.result.files} onOpen={setOpen} />}
          </Panel>
        </>}
      </div>}
      {open && <Drawer title={open.path ?? open.out.split(/[\\/]/).pop()} onClose={() => setOpen(null)}>
        {IMG.test(open.out) && <img src={fileUrl(open.out)} alt="" style={{ maxWidth: "100%", borderRadius: 8, marginBottom: 12 }} />}
        <KV rows={[[t("크기", "Size"), fmtBytes(open.size)], ["SHA-256", <span className="mono">{open.sha256}</span>], [t("구조 검증", "Structure check"), open.valid.why], [t("저장 위치", "Saved to"), <span className="mono">{open.out}</span>]]} />
        <a className="btn ghost" style={{ marginTop: 12 }} href={fileUrl(open.out)} download><Icon name="download" />{t("다운로드", "Download")}</a>
      </Drawer>}
    </Page>
  );
}

function Valid({ v }: { v: any }) {
  const { t } = useT();
  return v.ok === true ? <span className="chip ok"><Icon name="check" />{v.why || "OK"}</span> : v.ok === false ? <span className="chip bad"><Icon name="alert" />{v.why}</span>
    : <span className="chip" title={t("이 형식은 구조 검증기가 없습니다", "No structure validator for this type")}>{v.why || t("검증 안 함", "not checked")}</span>;
}

function Results({ files, onOpen }: { files: any[]; onOpen?: (f: any) => void }) {
  const { t } = useT();
  const ok = useMemo(() => files.filter((f) => f.valid.ok).length, [files]);
  return <div style={{ marginTop: 10 }}>
    <div className="row" style={{ marginBottom: 8 }}><Cat mood={ok ? "found" : "lost"} size={40} /><b>{t(`${files.length}개 저장 · 구조 검증 통과 ${ok}개`, `${files.length} saved · ${ok} pass the structure check`)}</b></div>
    <p className="small muted">{t("구조 검사는 파일 형식을 확인합니다. 원본과 일치하는지는 원본의 SHA-256과 비교하세요.", "Structure checks test file format. Compare SHA-256 with a known original to confirm an exact match.")}</p>
    <VTable rows={files} height={Math.min(360, 48 + files.length * 38)} rowH={38} onRow={onOpen} cols={[
      { h: t("파일", "File"), w: "minmax(0,1fr)", r: (f) => <span title={f.path ?? f.out}>{f.path ?? f.out.split(/[\\/]/).pop()}</span> },
      { h: t("크기", "Size"), w: "min(90px,18%)", cls: "num", r: (f) => fmtBytes(f.size) },
      { h: "SHA-256", w: "min(165px,22%)", cls: "mono", r: (f) => <span title={f.sha256}>{f.sha256.slice(0, 16)}…</span> },
      { h: t("검증", "Check"), w: "min(240px,26%)", r: (f) => f.partial
        ? <span className="chip warn" title={f.valid.why}>{t("일부만 저장", "Partial file")}</span> : <Valid v={f.valid} /> },
    ]} />
  </div>;
}

/* ============================================================== Partition Recovery */
export function PartitionPage() {
  const { t } = useT();
  const { fs, evId } = useFs();
  const { job, submit, err } = useSubmit();
  const d = fs.data;
  const cands: any[] = job?.status === "done" ? job.result.candidates : [];
  return (
    <Page id="partition" actions={evId && <button className="btn" disabled={job?.status === "running"} onClick={() => submit("partition_scan", { evidence_id: evId })}><Icon name="search" />{t("손실 파티션 스캔", "Scan for lost partitions")}</button>}>
      <NeedEvidence accepts={area("partition")!.accepts} />
      {evId && <div className="stack">
        <Learn link="c-partition-tables">{t("파티션 테이블이 지워져도 각 파티션의 첫 섹터(부트 섹터·슈퍼블록)는 남아 있는 경우가 많습니다. FAT 부트 섹터의 hidden sectors 값이 그 섹터의 실제 위치와 같으면 원래 시작 위치라는 강한 근거입니다.",
          "Even when the partition table is wiped, each partition's first sector (boot sector or superblock) often survives. A FAT boot sector whose hidden-sectors field equals its own LBA strongly suggests the original start.")}</Learn>
        {d && <Lens title={t("현재 디스크 배치와 발견한 후보", "Current layout and found candidates")} sub={d.volume.scheme ?? t("파티션 테이블 없음", "no partition table")}>
          <PartitionBar size={d.size} parts={d.volume.partitions} bs={d.volume.block_size}
            ghosts={cands.map((c) => ({ start: c.start_lba, len: c.sectors, label: `${c.fs}${c.opens ? " ✓" : " ✗"}`, ok: c.opens }))} />
          <p className="small" style={{ margin: "8px 0 0", color: "var(--lens-text-2)" }}>{cands.length ? t("점선 영역 = 스캔으로 찾은 파티션 후보 (✓ 실제로 열림)", "Dashed = candidates found by the scan (✓ actually opens)") : t("스캔하면 후보가 이 막대 위에 점선으로 나타납니다.", "After a scan, candidates appear here as dashed regions.")}</p>
        </Lens>}
        {err && <p className="err">{err}</p>}
        <JobBar job={job} />
        {job?.result && <CopyNotes r={job.result} />}
        {job?.status === "done" && <Panel title={t("후보", "Candidates")} icon="partition" sub={job.result.testdisk?.[0]?.error ? t(`TestDisk 교차 확인 실패: ${job.result.testdisk[0].error}`, `TestDisk cross-check failed: ${job.result.testdisk[0].error}`)
          : job.result.testdisk ? t("TestDisk 교차 확인 포함", "cross-checked with TestDisk") : t("TestDisk 없음: 교차 확인 생략", "TestDisk absent: no cross-check")} flush>
          {cands.length ? <table className="tbl"><thead><tr><th>FS</th><th className="num">{t("시작 LBA", "Start LBA")}</th><th className="num">{t("크기", "Size")}</th><th>{t("신뢰도", "Confidence")}</th><th>{t("근거", "Evidence")}</th><th>{t("열림 확인", "Opens")}</th><th>TestDisk</th></tr></thead>
            <tbody>{cands.map((c, i) => <tr key={i}><td><b>{c.fs}</b> {c.label}</td><td className="num mono">{c.start_lba}</td><td className="num">{fmtBytes(c.sectors * 512)}</td>
              <td><span className={`chip ${c.confidence === "high" ? "ok" : c.confidence === "medium" ? "amber" : ""}`}>{c.confidence}</span></td>
              <td className="small">{c.evidence.join(" · ")}</td>
              <td>{c.opens ? <span className="chip ok"><Icon name="check" />{t(`항목 ${c.preview_files}개`, `${c.preview_files} entries`)}</span> : <span className="chip bad">{t("열리지 않음", "does not open")}</span>}</td>
              <td>{c.testdisk_agrees === undefined ? <span className="muted">—</span> : c.testdisk_agrees ? <span className="chip ok">{t("일치", "agrees")}</span> : <span className="chip warn">{t("불일치", "differs")}</span>}</td></tr>)}</tbody></table>
            : <Empty mood="lost" title={t("후보 없음", "No candidates")}>{job.result.limits?.length ? t("읽은 곳에서는 부트 섹터·슈퍼블록을 찾지 못했습니다. 확인하지 못한 곳이 있습니다.", "None in the places that could be read. Some places were not examined.")
                : t("부트 섹터·슈퍼블록이 남아 있지 않습니다. 파일 카빙을 시도하세요.", "No boot sectors or superblocks survive. Try file carving.")}</Empty>}
        </Panel>}
        <Panel title={t("실제 디바이스에 적용", "Apply to a real device")} icon="lock" style={{ borderColor: "color-mix(in srgb, var(--danger) 40%, var(--border))" }}>
          <p className="muted" style={{ margin: 0 }}>{t("미리보기는 원본을 건드리지 않는 오버레이(읽기 시 패치)로만 합니다. 실제 디바이스에 파티션 테이블을 쓰는 기능은 보호 모드로 분리되어 이 버전에서 꺼져 있습니다. 후보를 이미지에서 검증한 뒤 파일 추출로 복구하세요.",
            "Previews use an overlay patched at read time; nothing is written. Writing a partition table to a real device is isolated behind a protected mode and disabled in this version. Validate on the image and recover by extracting files.")}</p>
        </Panel>
      </div>}
    </Page>
  );
}

/* ============================================================== Carving */
/** Thousands of carved files as one shape per type: files that share a place on the bar are drawn once. */
function marks(files: any[], size: number) {
  const at = new Map<string, Map<number, number>>();
  for (const f of files) {
    if (f.offset == null) continue;
    const k = `${f.type}|${f.valid.ok ? 1 : ""}`, x = Math.round((f.offset / size) * 2000) / 2;
    if (!at.has(k)) at.set(k, new Map());
    at.get(k)!.set(x, Math.max(at.get(k)!.get(x) ?? 2, Math.round((f.size / size) * 2000) / 2));
  }
  return [...at].map(([k, xs]) => { const [y, h] = k.endsWith("1") ? [8, 24] : [16, 16];
    return [k, [...xs].map(([x, w]) => `M${x} ${y}h${w}v${h}h-${w}z`).join("")] as [string, string]; });
}
const TYPE_COL: Record<string, string> = { jpg: "#F2B233", png: "#35D0BA", gif: "#8FB41F", pdf: "#FF8A8A", zip: "#8DB4FF" };
export function CarvingPage() {
  const { t } = useT();
  const { ev } = useCase("context");
  const evId = ev && ["raw", "e01"].includes(ev.kind) ? ev.id : null;
  const hasPR = useEngines().has("photorec");
  const [engine, setEngine] = useState<"dfc" | "photorec">("dfc");
  const [types, setTypes] = useState<string[]>(["jpg", "png", "gif", "pdf", "zip"]);
  const [custom, setCustom] = useState({ name: "", header_hex: "", footer_hex: "" });
  const [open, setOpen] = useState<any>(null);
  const { job, submit, err } = useSubmit();
  const files: any[] = job?.status === "done" ? job.result.files : [];
  return (
    <Page id="carving" actions={evId && <button className="btn" disabled={job?.status === "running"} onClick={() => submit("carve", { evidence_id: evId, types, engine: engine === "photorec" ? "photorec" : undefined, custom: custom.name && custom.header_hex ? [custom] : [] })}><Icon name="play" />{t("카빙 시작", "Start carving")}</button>}>
      <NeedEvidence accepts={area("carving")!.accepts} />
      {evId && <div className="stack">
        <Learn link="c-carving">{t("카빙은 파일시스템 기록 없이 원시 바이트에서 파일 시작(헤더)과 끝(푸터)을 찾습니다. 연속 저장을 가정하므로, 조각난 파일은 검증을 통과해도 원본과 다를 수 있습니다.",
          "Carving finds file starts (headers) and ends (footers) in raw bytes without file-system records. It assumes contiguous storage, so fragmented files may pass checks yet differ from the original.")}</Learn>
        <Panel title={t("설정", "Settings")} icon="carve">
          <div className="stack" style={{ gap: 12 }}>
            <div className="row"><b style={{ width: 90 }}>{t("엔진", "Engine")}</b>
              <Seg opts={[["dfc", t("DFC 카버", "DFC carver")], ["photorec", "PhotoRec"]]} on={engine} set={(v) => setEngine(v)} />
              {engine === "photorec" && !hasPR && <span className="chip warn">{t("PhotoRec 미설치 — 엔진 화면 참고", "PhotoRec not installed — see Engines")}</span>}
              <span className="muted small">{engine === "dfc" ? t("시그니처·구조 검증·중복 제거, 사용자 정의 시그니처 지원", "signatures, validation, de-dup, custom signatures") : t("CGSecurity PhotoRec 7.x, 수백 가지 형식 (외부 프로세스)", "CGSecurity PhotoRec 7.x, hundreds of formats (external process)")}</span></div>
            <div className="row"><b style={{ width: 90 }}>{t("형식", "Types")}</b>
              {["jpg", "png", "gif", "pdf", "zip"].map((x) => <button key={x} className={`chip ${types.includes(x) ? "amber on" : "outline"}`} aria-pressed={types.includes(x)}
                onClick={() => setTypes(types.includes(x) ? types.filter((y) => y !== x) : [...types, x])}>{x}</button>)}</div>
            {engine === "dfc" && <details><summary>{t("사용자 정의 시그니처", "Custom signature")}</summary>
              <div className="row" style={{ marginTop: 8 }}><input className="in" placeholder={t("이름", "name")} value={custom.name} onChange={(e) => setCustom({ ...custom, name: e.target.value })} />
                <input className="in mono" placeholder="header hex (52617221)" value={custom.header_hex} onChange={(e) => setCustom({ ...custom, header_hex: e.target.value })} />
                <input className="in mono" placeholder={t("footer hex (선택)", "footer hex (optional)")} value={custom.footer_hex} onChange={(e) => setCustom({ ...custom, footer_hex: e.target.value })} /></div></details>}
          </div>
        </Panel>
        {err && <p className="err">{err}</p>}
        <JobBar job={job} />
        {job?.result && <CopyNotes r={job.result} />}
        {job?.status === "done" && <>
          <div className="grid4">{Object.entries(job.result.stats).map(([k, v]: any) => <Stat key={k} label={k.toUpperCase()} value={v.count} tone={TYPE_COL[k]} sub={t(`구조 유효 ${v.valid}`, `${v.valid} valid`)} />)}</div>
          {ev && files.some((f) => f.offset != null) && <Lens title={t("디스크 어디에서 찾았나", "Where on the disk")} sub={fmtBytes(ev.size)}>
            <svg viewBox="0 0 1000 40" width="100%" height="40" role="img" aria-label={t("카빙 위치", "carve positions")}>
              <rect x="0" y="8" width="1000" height="24" rx="5" fill="#1A2633" />
              {files.length <= 400 ? files.filter((f) => f.offset != null).map((f, i) => <rect key={i} x={(f.offset / ev.size) * 1000} y={f.valid.ok ? 8 : 16} width={Math.max(2, (f.size / ev.size) * 1000)} height={f.valid.ok ? 24 : 16}
                fill={TYPE_COL[f.type] ?? "#C9D3DD"} opacity={f.valid.ok ? 1 : .45}><title>{`${f.type} @ ${f.offset} (${fmtBytes(f.size)})`}</title></rect>)
                : marks(files, ev.size).map(([k, d]) => { const [type, ok] = k.split("|"); return <path key={k} d={d} fill={TYPE_COL[type] ?? "#C9D3DD"} opacity={ok ? 1 : .45} />; })}
            </svg>
            <div className="row small">{Object.keys(job.result.stats).map((k) => <span key={k} style={{ display: "inline-flex", gap: 6, alignItems: "center" }}><i style={{ width: 11, height: 11, borderRadius: 3, background: TYPE_COL[k] ?? "#C9D3DD", display: "inline-block" }} />{k}</span>)}
              <span className="muted">{t("낮고 흐린 막대 = 구조 검증 실패", "short faded bar = failed structure check")}</span></div>
          </Lens>}
          <VGrid items={files} min={170} r={(f, i) => <button key={i} className="panel" style={{ padding: 8, textAlign: "left", cursor: "pointer" }} onClick={() => setOpen(f)}>
              {IMG.test(f.out) ? <Pic src={fileUrl(f.out)} alt="" style={{ width: "100%", aspectRatio: "4/3", objectFit: "cover", borderRadius: 8, background: "var(--surface-3)" }} />
                : <div style={{ aspectRatio: "4/3", display: "grid", placeItems: "center", borderRadius: 8, background: "var(--surface-3)" }}><Icon name="file" size={36} /></div>}
              <div className="row small" style={{ marginTop: 6, justifyContent: "space-between" }}><b>{f.type}</b><Valid v={f.valid} /></div>
              <div className="small muted mono ell">@{f.offset ?? "?"} · {fmtBytes(f.size)}</div></button>} />
          {!files.length && <Panel><Empty mood="lost" title={t("찾은 파일이 없습니다", "Nothing found")}>{t("다른 형식이나 PhotoRec 엔진을 시도해 보세요.", "Try other types or the PhotoRec engine.")}</Empty></Panel>}
        </>}
      </div>}
      {open && <Drawer title={`${open.type} @ ${open.offset ?? "?"}`} onClose={() => setOpen(null)}>
        {IMG.test(open.out) && <img src={fileUrl(open.out)} alt="" style={{ maxWidth: "100%", borderRadius: 8, marginBottom: 12 }} />}
        <KV rows={[[t("오프셋", "Offset"), <span className="mono">{open.offset}</span>], [t("섹터", "Sector"), open.sector], [t("크기", "Size"), fmtBytes(open.size)], ["SHA-256", <span className="mono">{open.sha256}</span>],
          ...(open.copies?.length ? [[t("같은 파일이 있는 다른 위치", "Same file also at"), <span className="mono">{open.copies.slice(0, 20).join(", ")}{open.copies.length > 20 ? ` … (${open.copies.length})` : ""}</span>] as [any, any]] : []),
          [t("구조 검증", "Check"), <Valid v={open.valid} />], [t("저장 위치", "Saved to"), <span className="mono">{open.out}</span>]]} />
        <div className="row" style={{ marginTop: 12 }}><a className="btn ghost" href={fileUrl(open.out)} download><Icon name="download" />{t("다운로드", "Download")}</a>
          {open.offset != null && <a className="btn ghost" href="#/pro/hex" onClick={() => sessionStorage.setItem("dfc.hexgo", String(open.offset))}><Icon name="hex" />{t("Hex에서 위치 보기", "Show in Hex")}</a>}</div>
      </Drawer>}
    </Page>
  );
}

/* ============================================================== Media */
export function MediaPage() {
  const { t } = useT();
  const { c } = useCase("context");
  const [kind, setKind] = useState("all");
  const [open, setOpen] = useState<number | null>(null);
  const { data: files, error } = useApi<any[]>(c ? `/api/cases/${c.id}/files` : null, [c]);
  const media = useMemo(() => (files ?? []).filter((f: any) => IMG.test(f.out) && (kind === "all" || f.kind === kind)), [files, kind]);
  useEffect(() => {
    if (open === null) return;
    const k = (e: KeyboardEvent) => { if (e.key === "ArrowRight") setOpen((o) => Math.min((o ?? 0) + 1, media.length - 1)); if (e.key === "ArrowLeft") setOpen((o) => Math.max((o ?? 0) - 1, 0)); };
    addEventListener("keydown", k); return () => removeEventListener("keydown", k);
  }, [open, media.length]);
  const f = open !== null ? media[open] : null;
  return (
    <Page id="media" actions={<Seg opts={[["all", t("전체", "All")], ["recover_deleted", t("삭제 복구", "Deleted")], ["carve", t("카빙", "Carved")]]} on={kind} set={setKind} />}>
      {!c ? <NeedEvidence /> : <>
        <Learn link="c-carving">{t("같은 사진이 삭제 복구와 카빙 양쪽에서 나올 수 있습니다. SHA-256이 같으면 같은 파일입니다.", "The same picture can come from both deleted recovery and carving; equal SHA-256 means the same file.")}</Learn>
        {error && <p className="err" role="alert">{error}</p>}
        <VGrid items={media} min={160} r={(m: any, i: number) => <button key={i} className="panel" style={{ padding: 8, textAlign: "left", cursor: "pointer" }} onClick={() => setOpen(i)}>
            <Pic src={fileUrl(m.out)} alt={m.path ?? m.out} style={{ width: "100%", aspectRatio: "1", objectFit: "cover", borderRadius: 8, background: "var(--surface-3)" }} />
            <div className="small" style={{ marginTop: 6, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{m.path ?? m.out.split(/[\\/]/).pop()}</div>
            <div className="row small" style={{ justifyContent: "space-between" }}><Valid v={m.valid} /><span className="muted">#{m.job}</span></div></button>} />
        {files && !media.length && <Panel><Empty mood="idle" title={t("아직 사진이 없습니다", "No pictures yet")} action={<div className="row"><a className="btn" href="#/pro/deleted">{t("삭제 파일 복구", "Deleted Recovery")}</a><a className="btn ghost" href="#/pro/carving">{t("파일 카빙", "File Carving")}</a></div>}>
          {t("삭제 파일 복구나 카빙을 실행하면 이 사건의 결과 사진이 모두 모입니다.", "Run deleted recovery or carving; every picture from this case gathers here.")}</Empty></Panel>}
      </>}
      {f && <div className="overlay" style={{ placeItems: "center", padding: 20, background: "rgba(5,9,14,.85)" }} onClick={() => setOpen(null)}>
        <div onClick={(e) => e.stopPropagation()} style={{ display: "grid", gridTemplateColumns: "minmax(0,1fr) 320px", gap: 16, width: "min(1200px, 96vw)", maxHeight: "90vh" }}>
          <img src={fileUrl(f.out)} alt="" style={{ maxWidth: "100%", maxHeight: "88vh", objectFit: "contain", margin: "auto" }} />
          <div className="panel pad" style={{ overflow: "auto" }}>
            <div className="row" style={{ marginBottom: 10 }}><b style={{ flex: 1 }}>{f.path ?? f.out.split(/[\\/]/).pop()}</b><button className="iconbtn" onClick={() => setOpen(null)} aria-label="close"><Icon name="x" /></button></div>
            <KV rows={[[t("출처", "Source"), `${f.kind === "carve" ? t("카빙", "carving") : t("삭제 복구", "deleted recovery")} · job #${f.job}`], [t("크기", "Size"), fmtBytes(f.size)],
              ["SHA-256", <span className="mono">{f.sha256}</span>], [t("구조", "Structure"), <Valid v={f.valid} />], [t("오프셋", "Offset"), f.offset]]} />
            <div className="row" style={{ marginTop: 12 }}><button className="btn ghost small" disabled={open === 0} onClick={() => setOpen(open! - 1)}><Icon name="back" />{t("이전", "Prev")}</button>
              <span className="muted small">{open! + 1}/{media.length}</span>
              <button className="btn ghost small" disabled={open === media.length - 1} onClick={() => setOpen(open! + 1)}>{t("다음", "Next")}<Icon name="chev" /></button>
              <a className="btn ghost small" href={fileUrl(f.out)} download><Icon name="download" /></a></div>
          </div>
        </div>
      </div>}
    </Page>
  );
}

/* ============================================================== Imaging */
export function ImagingPage() {
  const { t } = useT();
  const { ev, c } = useCase("context");
  const evId = ev && ["raw", "e01"].includes(ev.kind) ? ev.id : null;
  const { has } = useEngines();
  const [engine, setEngine] = useState<"dfc" | "ddrescue" | "e01">("dfc");
  const [sim, setSim] = useState(c?.kind === "training");
  useEffect(() => setSim(c?.kind === "training"), [c?.kind]);
  const { job, submit, err } = useSubmit();
  // after a reload, still show the most recent finished imaging run of this evidence
  const { data: past } = useApi<any[]>(evId ? "/api/jobs?limit=200" : null, [evId, job?.status]);
  const prev = (past ?? []).find((j) => j.kind === "image" && j.status === "done" && j.params?.evidence_id === evId);
  const r = job?.status === "done" ? job.result : prev?.result ?? null;
  const ENG: Record<string, [string, string, string, string]> = {
    dfc: ["DFC 이미저", "DFC imager", "ddrescue 방식 2단계 + 맵 파일 재개. 실습 이미지의 불량 섹터 시뮬레이션 가능", "ddrescue-style two passes + resumable map. Can simulate lab bad sectors"],
    ddrescue: ["GNU ddrescue", "GNU ddrescue", "실제 ddrescue로 raw 이미지와 mapfile 생성", "Real ddrescue: raw image + mapfile"],
    e01: ["E01 (ewfacquire)", "E01 (ewfacquire)", "EnCase 6 형식, deflate 압축, MD5·SHA-1 내장 → ewfverify로 검증", "EnCase 6 format, deflate, embedded MD5+SHA-1 → verified with ewfverify"],
  };
  return (
    <Page id="imaging" actions={evId && <button className="btn" disabled={job?.status === "running" || ev?.kind === "e01" || (engine !== "dfc" && !has(engine === "e01" ? "ewf_tools" : "ddrescue"))}
      onClick={() => submit("image", { evidence_id: evId, simulate_lab: engine === "dfc" && sim, engine: engine === "dfc" ? undefined : engine })}><Icon name="imaging" />{t("이미징 시작", "Start imaging")}</button>}>
      <NeedEvidence accepts={area("imaging")!.accepts} />
      {evId && <div className="stack">
        <Learn link="c-imaging">{t("고장 나는 디스크는 읽을수록 나빠질 수 있으므로 스캔보다 이미징이 먼저입니다. 1단계에서 잘 읽히는 곳을 먼저 확보하고, 2단계에서 실패 구역을 섹터 단위로 재시도합니다.",
          "A failing disk can degrade as you read it, so image before scanning. Pass 1 rescues the easy areas; pass 2 retries failed areas sector by sector.")}</Learn>
        <Panel title={t("엔진", "Engine")} icon="imaging">
          <div className="grid3">{(["dfc", "ddrescue", "e01"] as const).map((k) => {
            const avail = k === "dfc" || has(k === "e01" ? "ewf_tools" : "ddrescue");
            return <button key={k} className="panel pad" aria-pressed={engine === k} onClick={() => setEngine(k)}
              style={{ textAlign: "left", cursor: "pointer", borderColor: engine === k ? "var(--amber)" : undefined, boxShadow: engine === k ? "0 0 0 3px var(--amber-soft)" : undefined }}>
              <div className="row" style={{ justifyContent: "space-between" }}><b>{t(ENG[k][0], ENG[k][1])}</b>{avail ? <span className="chip ok">{t("사용 가능", "available")}</span> : <span className="chip warn">{t("미설치", "not installed")}</span>}</div>
              <p className="muted small" style={{ margin: "6px 0 0" }}>{t(ENG[k][2], ENG[k][3])}</p></button>; })}</div>
          {engine === "dfc" && <label className="row" style={{ marginTop: 12 }}><input type="checkbox" checked={sim} onChange={(e) => setSim(e.target.checked)} />
            {t("실습 이미지에 정의된 불량 섹터를 흉내 내기", "Simulate the lab image's defined bad sectors")} <span className="chip sim">{t("시뮬레이션", "simulation")}</span></label>}
          <p className="muted small" style={{ margin: "10px 0 0" }}><Icon name="lock" size={13} /> {t("출력은 사건 폴더의 images/ 아래에 만들어지며, 원본과 같은 장치에는 쓰지 않습니다.", "Output goes to the case folder's images/, never onto the source device.")}</p>
        </Panel>
        {ev?.kind === "e01" && <p className="muted" style={{ margin: 0 }}>{t("E01은 이미 복제본이라 다시 복제하지 않습니다. 이 증거로 바로 분석하세요.", "An E01 is a copy already and is not copied again. Analyse this evidence as it is.")}</p>}
        {err && <p className="err">{err}</p>}
        <JobBar job={job} />
        <CopyAnew job={job} submit={submit} />
        {r && r.e01 && <Panel title={t("E01 결과", "E01 result")} icon="evidence" right={r.verify?.ok && r.md5_match ? <span className="chip ok"><Icon name="check" />{t("검증 통과", "verified")}</span> : <span className="chip bad">{t("검증 실패", "verification failed")}</span>}>
          <div className="row" style={{ alignItems: "flex-start", gap: 18 }}><Cat mood={r.verify?.ok && r.md5_match ? "found" : "lost"} size={64} />
            <KV rows={[[t("파일", "File"), <span className="mono">{r.e01}</span>], [t("크기(압축)", "Size (compressed)"), fmtBytes(r.size)],
              [t("E01에 저장된 MD5", "MD5 stored in E01"), <span className="mono">{r.verify?.md5_stored}</span>], [t("ewfverify 재계산 MD5", "MD5 recomputed by ewfverify"), <span className="mono">{r.verify?.md5_calculated}</span>],
              [t("원본 MD5", "Source MD5"), <span className="mono">{r.source_md5}</span>], [t("원본과 일치", "Matches source"), r.md5_match ? t("예", "yes") : t("아니오", "no")]]} /></div>
          <CopyNotes r={r} />
        </Panel>}
        {r && !r.e01 && <Panel title={t("이미징 결과", "Imaging result")} icon="imaging" right={r.source_match === true ? <span className="chip ok"><Icon name="check" />{t("원본과 해시 일치", "hash matches source")}</span>
          : r.source_match === false ? <span className="chip bad">{t("원본과 해시 다름", "hash differs from source")}</span> : null}>
          <CopyNotes r={r} />
          <div className="grid4" style={{ marginBottom: 14 }}>
            <Stat label={t("확보", "Rescued")} value={fmtBytes(r.rescued)} sub={`/ ${fmtBytes(r.size)}`} tone="var(--ok)" />
            <Stat label={t("불량", "Bad")} value={fmtBytes(r.bad_bytes)} tone="var(--danger)" sub={t(`${(r.bad_sectors ?? []).length}개 구역`, `${(r.bad_sectors ?? []).length} ranges`)} />
            <Stat label={t("확보율", "Rescued %")} value={`${((r.rescued / r.size) * 100).toFixed(3)}%`} />
            <Stat label="SHA-256" value={<span className="mono" style={{ fontSize: 13 }}>{r.sha256?.slice(0, 16)}…</span>} sub={t("이미지 파일 해시", "image file hash")} />
          </div>
          <Lens title={t("섹터 맵", "Rescue map")}><SectorMap map={r.map} size={r.size} /></Lens>
          {(r.bad_sectors ?? []).length > 0 && <p className="small" style={{ marginTop: 10 }}>{t("불량 섹터 범위 (LBA × 개수)", "Bad ranges (LBA × count)")}: <span className="mono">{r.bad_sectors.map((b: any) => `${b[0]}×${b[1]}`).join("  ")}</span></p>}
          {r.map_file && <p className="small muted">mapfile: <span className="mono">{r.map_file}</span></p>}
        </Panel>}
      </div>}
    </Page>
  );
}

/* ============================================================== Hex */
const TPL_LABEL: Record<string, string> = { mbr: "MBR", gpt: "GPT header", fat_boot: "FAT boot sector", fat_dirent: "FAT directory entries",
  ntfs_boot: "NTFS boot sector", mft_record: "MFT record", ext_super: "ext superblock" };

export function HexPage() {
  const { t } = useT();
  const { ev } = useCase("context");
  const evId = ev && ["raw", "e01"].includes(ev.kind) ? ev.id : null;
  const [off, setOff] = useState(() => { const g = sessionStorage.getItem("dfc.hexgo"); sessionStorage.removeItem("dfc.hexgo"); return g ? Number(g) - (Number(g) % 16) : 0; });
  const [tpl, setTpl] = useState("");
  const [hover, setHover] = useState<any>(null);
  const [q, setQ] = useState("");
  const [search, setSearch] = useState<{ ev: number | null; hits: number[] | null }>({ ev: null, hits: null });
  const hits = search.ev === evId ? search.hits : null;  // of this evidence
  const setHits = (h: number[] | null) => setSearch({ ev: evId, hits: h });
  const [goto, setGoto] = useState("");
  const fs = useApi<any>(evId ? `/api/evidence/${evId}/fs` : null, [evId]);
  const { data, error } = useApi<any>(evId ? `/api/evidence/${evId}/hex?offset=${off}&length=512${tpl ? `&template=${tpl}` : ""}` : null, [evId, off, tpl]);
  useEffect(() => {
    const k = (e: KeyboardEvent) => {
      if (/INPUT|SELECT|TEXTAREA/.test((e.target as HTMLElement).tagName)) return;
      if (e.key === "PageDown" || e.key === "j") setOff((o) => o + 512);
      if (e.key === "PageUp" || e.key === "k") setOff((o) => Math.max(0, o - 512));
    };
    addEventListener("keydown", k); return () => removeEventListener("keydown", k);
  }, []);
  const jumps: [string, number][] = [["LBA 0", 0], ...((fs.data?.volume?.partitions ?? []).filter((p: any) => p.allocated).map((p: any) => [`${p.desc.replace(/\s*\(0x..\)/, "").slice(0, 18)} @${p.start}`, p.offset]) as [string, number][]),
    ...((fs.data?.filesystems ?? []).filter((f: any) => f.fs && !(fs.data?.volume?.partitions ?? []).some((p: any) => p.offset === f.offset)).map((f: any) => [`${f.fs} @${f.offset / 512}`, f.offset]) as [string, number][])];
  return (
    <Page id="hex" full>
      <NeedEvidence accepts={area("hex")!.accepts} />
      {evId && <div className="stack">
        <Learn link="c-partition-tables">{t("필드에 마우스를 올리면 해당 바이트가 강조됩니다. 디스크의 모든 구조는 결국 정해진 위치의 바이트이고, 엔진은 이 바이트를 해석할 뿐입니다.",
          "Hover a field to highlight its bytes. Every disk structure is just bytes at known positions; engines only interpret them.")}</Learn>
        <div className="row">
          <button className="btn ghost small" onClick={() => setOff(Math.max(0, off - 512))}><Icon name="back" />{t("이전 섹터", "Prev")}</button>
          <span className="mono chip outline">LBA {Math.floor(off / 512)} · {off.toLocaleString()} · 0x{off.toString(16)}</span>
          <button className="btn ghost small" onClick={() => setOff(off + 512)}>{t("다음 섹터", "Next")}<Icon name="chev" /></button>
          <form onSubmit={(e) => { e.preventDefault(); const v = goto.trim(); const n = v.startsWith("0x") ? parseInt(v, 16) : v.toLowerCase().startsWith("lba") ? parseInt(v.slice(3)) * 512 : parseInt(v); if (!isNaN(n)) setOff(n - (n % 16)); }}>
            <input className="in mono" style={{ width: 170 }} aria-label={t("이동", "go to")} placeholder="offset · 0x… · lba2048" value={goto} onChange={(e) => setGoto(e.target.value)} /></form>
          <select className="in" value={tpl} onChange={(e) => setTpl(e.target.value)} aria-label={t("템플릿", "template")}>
            <option value="">{t("템플릿 자동", "Template: auto")}</option>{Object.entries(TPL_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
          <form className="row" onSubmit={async (e) => { e.preventDefault(); if (q) setHits((await api(`/api/evidence/${evId}/search_bytes?q=${encodeURIComponent(q)}&hex=${/^[0-9a-f\s]+$/i.test(q) && q.replace(/\s/g, "").length % 2 === 0}`)).hits); }}>
            <input className="in" style={{ width: 200 }} aria-label={t("바이트 검색", "byte search")} placeholder={t("검색: 텍스트 또는 hex", "Search: text or hex")} value={q} onChange={(e) => setQ(e.target.value)} /></form>
          <span className="muted small">PageUp/PageDown · j/k</span>
        </div>
        <div className="row">{jumps.map(([l, o]) => <button key={l + o} className={`chip ${off === o ? "amber on" : "outline"}`} onClick={() => setOff(o)}><Icon name="flag" />{l}</button>)}</div>
        {hits && <div className="row small">{hits.length ? <>{t(`일치 ${hits.length}개`, `${hits.length} hits`)}: {hits.slice(0, 30).map((h) => <button key={h} className="chip outline mono" onClick={() => setOff(h - (h % 512))}>{h}</button>)}</> : <span className="muted">{t("일치 없음", "no hits")}</span>}</div>}
        {error && <p className="err">{error}</p>}
        {data && <Split id="hex" init={[760]}>
          <Lens title={`LBA ${Math.floor(data.offset / 512)}`} sub={data.template ? TPL_LABEL[data.template] : t("인식된 구조 없음", "no structure recognized")}><HexView hex={data.hex} offset={data.offset} fields={data.fields} hover={hover} setHover={setHover} /></Lens>
          <Panel title={data.template ? TPL_LABEL[data.template] : t("구조 필드", "Structure fields")} icon="layers" flush>
            {data.fields.length ? <table className="tbl"><thead><tr><th>{t("필드", "Field")}</th><th className="num">+off</th><th>{t("값", "Value")}</th></tr></thead>
              <tbody>{data.fields.map((f: any, i: number) => <tr key={i} className={hover === f ? "sel" : ""} onMouseEnter={() => setHover(f)} onMouseLeave={() => setHover(null)}>
                <td>{f.name}</td><td className="num mono">{f.offset - data.offset}</td><td className="mono" style={{ overflowWrap: "anywhere" }}>{String(f.value)}</td></tr>)}</tbody></table>
              : <Empty mood="think" title={t("이 섹터는 알려진 구조가 아닙니다", "Not a known structure")}>{t("위 바로가기로 파티션 시작이나 LBA 0으로 가 보세요.", "Use the shortcuts above to jump to a partition start or LBA 0.")}</Empty>}
          </Panel>
        </Split>}
      </div>}
    </Page>
  );
}

