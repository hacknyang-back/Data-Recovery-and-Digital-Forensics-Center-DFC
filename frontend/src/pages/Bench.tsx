import { Cat } from "../brand/Cat";
import { Icon } from "../brand/Icons";
import { fmtBytes, fmtTs, JOB_NAMES, jobState, useApi, useCase, useEngines, useSt, useT } from "../lib";
import { Empty, Lens, Panel } from "../ui";
import { BlockMap, MapLegend, useBlockMap, ZoomToggle } from "../viz";

export default function Bench() {
  const { t, tt } = useT();
  const st = useSt();
  const { c, ev } = useCase("context");
  const { data: jobs } = useApi<any[]>("/api/jobs?limit=8", [st.bump]);
  const { data: cases } = useApi<any[]>("/api/cases");
  const { data: prog } = useApi<any>("/api/edu/progress");
  const { list: engines, sys } = useEngines();
  const disk = ev && ["raw", "e01"].includes(ev.kind) ? ev : null;
  const fs = useApi<any>(disk ? `/api/evidence/${disk.id}/fs` : null, [disk?.id]);
  const off = (fs.data?.filesystems ?? []).find((f: any) => f.fs)?.offset;
  const map = useBlockMap(disk?.id ?? null, off, 1024);
  const avail = engines.filter((e) => e.available).length;
  const running = (jobs ?? []).filter((j) => j.status === "running" || j.status === "queued");
  const delCount = map.data?.deleted?.length;
  return (
    <div className="page">
      <section className="panel hero">
        <div style={{ padding: "26px 28px", display: "grid", gap: 14, alignContent: "center" }}>
          <div className="row" style={{ gap: 16, alignItems: "center" }}>
            <Cat mood={running.length ? "scan" : delCount ? "found" : "idle"} size={92} />
            <div><h1 style={{ fontSize: 26 }}>{t("루페가 증거를 지키고 있어요", "Loupe is watching the evidence")}</h1>
              <p className="muted" style={{ margin: "4px 0 0" }}>{t("복구·포렌식·학습이 같은 엔진, 같은 사건 데이터 위에서 이어집니다. 원본은 언제나 읽기 전용입니다.", "Recovery, forensics and learning run on the same engines and the same case data. Evidence is always read-only.")}</p></div>
          </div>
          <div className="row">
            {c ? <a className="btn" href="#/pro/case"><Icon name="workspace" />{t("사건 작업공간 열기", "Open case workspace")}</a> : <a className="btn" href="#/cases"><Icon name="cases" />{t("사건 열기·만들기", "Open or create a case")}</a>}
            <a className="btn ghost" href="#/edu/easy"><Icon name="easy" />{t("처음이라면 Easy Center", "New? Easy Center")}</a>
            <a className="btn ghost" href="#/edu/practice"><Icon name="practice" />Practice Lab</a>
          </div>
        </div>
        <Lens title={disk ? disk.label : t("지금 보고 있는 증거", "Current evidence")} sub={disk ? `${disk.kind} · ${fmtBytes(disk.size)}` : undefined} style={{ borderRadius: 0, border: 0 }}
          right={disk && <a className="chip" href="#/pro/disk">{t("디스크 탐색기", "Disk Explorer")} <Icon name="chev" /></a>}>
          {map.data ? <>
            <BlockMap map={map.data} cols={64} />
            <MapLegend map={map.data} />
            <div className="row small" style={{ marginTop: 10 }}>
              {delCount ? <a className="chip" href="#/pro/deleted" style={{ background: "rgba(53,208,186,.14)", color: "#35D0BA" }}>{t(`삭제 파일 ${delCount}개 발견 → 복구 가능성 보기`, `${delCount} deleted files → see recoverability`)}</a>
                : <span className="muted">{t("삭제 파일 흔적 없음", "No deleted-file traces")}</span>}
              <span className="spacer" /><ZoomToggle m={map} />
            </div>
          </> : <div style={{ display: "grid", placeItems: "center", minHeight: 200, color: "var(--lens-text-2)", textAlign: "center", gap: 8 }}>
            <Cat mood="think" size={60} /><span>{disk ? t("블록 맵을 읽는 중…", "Reading block map…") : ev ? t(`${ev.kind} 증거입니다. 해당 분석 화면에서 여세요.`, `This is ${ev.kind} evidence. Open it in its analysis screen.`) : t("상단의 사건·증거 선택기에서 디스크 이미지를 고르면 여기에 블록 지도가 나타납니다.", "Pick a disk image in the case/evidence switcher above; its block map appears here.")}</span></div>}
        </Lens>
      </section>

      <div className="grid3">
        <Panel title={t("작업", "Jobs")} icon="refresh" sub={running.length ? t(`${running.length}개 실행 중`, `${running.length} running`) : undefined}>
          {(jobs ?? []).map((j) => { const s = jobState(j); return <div key={j.id} style={{ display: "grid", gap: 4, padding: "6px 0", borderBottom: "1px solid var(--border)" }}>
            <div className="row" style={{ justifyContent: "space-between" }}><span>{t(...(JOB_NAMES[j.kind] ?? [j.kind, j.kind]))} <span className="muted">#{j.id}</span></span>
              <span className={`chip ${s.tone}`}>{t(...s.label)}</span></div>
            {j.status === "running" && <div className="bar"><i style={{ width: `${(j.progress ?? 0) * 100}%` }} /></div>}</div>; })}
          {!jobs?.length && <p className="muted">{t("아직 작업이 없습니다.", "No jobs yet.")}</p>}
        </Panel>
        <Panel title={t("최근 사건", "Recent cases")} icon="cases" right={<a className="small" href="#/cases">{t("전체", "All")}</a>}>
          {(cases ?? []).slice(0, 7).map((x) => <a key={x.id} href="#/pro/case" onClick={() => { st.setCaseId(x.id); st.setEvId(null); }}
            style={{ display: "flex", gap: 8, alignItems: "center", padding: "6px 0", borderBottom: "1px solid var(--border)", color: "inherit", textDecoration: "none" }}>
            <i style={{ width: 4, alignSelf: "stretch", borderRadius: 2, background: x.kind === "training" ? "var(--sim)" : "var(--real)" }} />
            <span style={{ flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{x.name}</span>
            <span className="muted small">{t(`증거 ${x.n_evidence}`, `${x.n_evidence} ev`)}</span></a>)}
          {!cases?.length && <Empty mood="idle" title={t("사건이 없습니다", "No cases")} />}
        </Panel>
        <Panel title={t("학습", "Learning")} icon="learn" right={<a className="small" href="#/edu/assessment">{t("역량 평가", "Assessment")}</a>}>
          {(prog?.items ?? []).slice(0, 5).map((p: any) => <div key={p.item} style={{ padding: "5px 0" }}>
            <div className="row small" style={{ justifyContent: "space-between" }}><span>{p.item}{p.old && <span className="chip outline" style={{ marginLeft: 6 }}>{t("이전 문항", "older questions")}</span>}</span><span className="mono">{Math.round(p.best * 100)}%</span></div>
            <div className={`bar ${p.best >= .8 ? "ok" : ""}`}><i style={{ width: `${p.best * 100}%` }} /></div></div>)}
          {!prog?.items?.length && <p className="muted">{t("아직 기록이 없습니다. Practice Lab에서 첫 실습을 시작하세요.", "No attempts yet. Start your first Practice Lab task.")}</p>}
          {prog?.recommend?.length > 0 && <><h4 style={{ fontSize: 12.5, margin: "12px 0 4px", color: "var(--text-3)" }}>{t("다음에 볼 것", "Review next")}</h4>
            {prog.recommend.slice(0, 3).map((r: any) => <a key={r.id} className="row small" style={{ padding: "3px 0" }} href={`#/edu/${r.kind === "concepts" ? "learn" : r.kind === "visuals" ? "visual" : "practice"}/${r.id}`}><Icon name="bulb" size={14} />{tt(r.title)}</a>)}</>}
        </Panel>
      </div>
      <Panel title={t("엔진", "Engines")} icon="engines" style={{ marginTop: 14 }} sub={t(`사용 가능 ${avail} / ${engines.length} · 데이터 여유 ${fmtBytes(sys?.disk?.free)}`, `${avail} of ${engines.length} available · ${fmtBytes(sys?.disk?.free)} free`)}
        right={<a className="small" href="#/engines">{t("자세히", "Details")}</a>}>
        <div className="row" style={{ gap: 6 }}>{engines.map((e) => <span key={e.id} className={`chip ${e.available ? "ok" : "warn"}`} title={e.available ? e.version : e.install}>{e.available ? <Icon name="check" /> : <Icon name="alert" />}{e.name.replace(/\s*\(.*\)/, "")}</span>)}</div>
        <p className="muted small" style={{ margin: "10px 0 0" }}>{t("마지막 확인", "Checked")} {fmtTs(Date.now() / 1000)} · v{sys?.version}</p>
      </Panel>
    </div>
  );
}
