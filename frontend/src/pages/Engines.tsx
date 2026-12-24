import { Icon } from "../brand/Icons";
import { fmtBytes, useEngines, useT } from "../lib";
import { Page, Panel, Stat } from "../ui";

export default function EnginesPage() {
  const { t, tt } = useT();
  const { list, sys, error } = useEngines();
  if (!sys) return <Page id="engines">{error ? <p className="err" role="alert">{t("엔진 상태를 읽지 못했습니다", "Could not read engine status")}: {error}</p>
    : <p className="muted">{t("엔진 상태를 확인하는 중…", "Checking engines…")}</p>}</Page>;
  const avail = list.filter((e) => e.available);
  return (
    <Page id="engines">
      <div className="grid4" style={{ marginBottom: 14 }}>
        <Stat icon="engines" label={t("사용 가능 엔진", "Available engines")} value={`${avail.length} / ${list.length}`} tone="var(--ok)" />
        <Stat icon="alert" label={t("없는 엔진", "Missing")} value={list.length - avail.length} tone={list.length - avail.length ? "var(--warn)" : undefined} sub={t("해당 기능만 설치 안내 표시", "only those features show install hints")} />
        <Stat icon="disk" label={t("데이터 여유 공간", "Data free space")} value={fmtBytes(sys.disk.free)} sub={`/ ${fmtBytes(sys.disk.total)}`} />
        <Stat icon="lock" label={t("동작 모드", "Mode")} value={sys.mode === "read-only" ? t("읽기 전용", "Read-only") : sys.mode} tone="var(--amber)" sub={<span className="mono" style={{ overflowWrap: "anywhere" }}>{sys.data_dir}</span>} />
      </div>
      <Panel flush>
        <table className="tbl"><thead><tr><th>{t("엔진", "Engine")}</th><th>{t("상태", "Status")}</th><th>{t("버전 / 설치 방법", "Version / how to install")}</th><th>{t("라이선스·통합 방식", "License & integration")}</th><th>{t("쓰는 기능", "Used by")}</th></tr></thead>
          <tbody>{list.map((e) => <tr key={e.id}><td><b>{e.name}</b></td>
            <td>{e.available ? <span className="chip ok"><Icon name="check" />{t("사용 가능", "available")}</span> : <span className="chip warn"><Icon name="alert" />{e.unsupported ? t("미지원", "unsupported") : e.separate ? t("준비 안 됨", "not set up") : t("없음", "missing")}</span>}</td>
            <td className="mono small" style={{ overflowWrap: "anywhere" }}>{e.available ? e.version : e.install}</td><td className="small" style={{ overflowWrap: "anywhere" }}>{e.license}</td>
            <td><div className="row" style={{ gap: 4 }}>{e.features.map((f: string) => <a key={f} className="chip outline" href={`#/pro/${f}`}>{f}</a>)}</div></td></tr>)}</tbody></table>
      </Panel>
      {sys.real_devices?.reason && <p className="muted small" style={{ marginTop: 12 }}><Icon name="lock" size={13} /> {tt(sys.real_devices.reason)}</p>}
      <p className="muted small" style={{ marginTop: 12 }}>{sys.platform === "windows" ? t("엔진은 이 프로그램 폴더 안(tools)에 있는 것을 먼저 씁니다. 엔진별 Windows 지원 상태는 docs/windows/ENGINE_COMPATIBILITY.md에 정리되어 있습니다.",
        "Engines inside this program's own tools folder are used first. Windows support per engine is listed in docs/windows/ENGINE_COMPATIBILITY.md.") : t("관리자 권한이 필요한 설치는 docs/ADMIN_INSTALL.md에 정리되어 있습니다. 사용자 권한 엔진은 scripts/fetch-tools.sh로 tools/root에 받습니다.",
        "Installs that need admin rights are listed in docs/ADMIN_INSTALL.md. User-level engines are fetched into tools/root by scripts/fetch-tools.sh.")}</p>
    </Page>
  );
}
