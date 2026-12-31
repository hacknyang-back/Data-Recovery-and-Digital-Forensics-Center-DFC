/** One registry for navigation, palette, page headers and honest status (mirrors docs/PROJECT_STATUS.md).
 * status: verified = checked with a real engine + real/lab data in automated tests; impl = implemented, not yet
 * verified that way; sim = educational simulation. */
export type Status = "verified" | "impl" | "sim";
export type Area = { id: string; group: string; icon: string; ko: string; en: string; dko: string; den: string; status: Status;
  accepts?: string[]; href?: string };

const DISK = ["raw", "e01"];

export const GROUPS: [string, string, string][] = [
  ["overview", "개요", "Overview"], ["evidence", "증거와 사건", "Evidence & cases"], ["recovery", "복구", "Recovery"],
  ["forensics", "포렌식 분석", "Forensic analysis"], ["edu", "교육 센터", "Education"], ["system", "시스템", "System"],
];

export const AREAS: Area[] = [
  { id: "bench", group: "overview", icon: "bench", ko: "작업대", en: "Workbench", dko: "진행 중 작업, 최근 사건, 학습 진도", den: "Jobs, cases, progress", status: "verified", href: "#/" },
  { id: "cases", group: "overview", icon: "cases", ko: "사건 목록", en: "Cases", dko: "사건 만들기·열기", den: "Create and open cases", status: "verified", href: "#/cases" },
  { id: "case", group: "evidence", icon: "workspace", ko: "사건 작업공간", en: "Case Workspace", dko: "증거·작업·메모·검색", den: "Evidence, jobs, notes, search", status: "verified" },
  { id: "evidence", group: "evidence", icon: "evidence", ko: "증거 센터", en: "Evidence Center", dko: "해시·무결성·연속성·연결 관계", den: "Hashes, integrity, custody, relations", status: "verified" },
  { id: "reports", group: "evidence", icon: "report", ko: "보고서·내보내기", en: "Reports & Export", dko: "출처가 표기된 보고서", den: "Reports with provenance", status: "verified" },
  { id: "disk", group: "recovery", icon: "disk", ko: "디스크 탐색기", en: "Disk Explorer", dko: "파티션·파일시스템·블록 맵", den: "Partitions, file systems, block map", status: "verified", accepts: DISK },
  { id: "deleted", group: "recovery", icon: "undelete", ko: "삭제 파일 복구", en: "Deleted Recovery", dko: "복구 가능성 등급과 근거", den: "Recoverability grades with reasons", status: "verified", accepts: DISK },
  { id: "partition", group: "recovery", icon: "partition", ko: "파티션 복구", en: "Partition Recovery", dko: "손실 파티션 탐색·미리보기", den: "Find and preview lost partitions", status: "verified", accepts: DISK },
  { id: "carving", group: "recovery", icon: "carve", ko: "파일 카빙", en: "File Carving", dko: "시그니처 기반 추출", den: "Signature-based extraction", status: "verified", accepts: DISK },
  { id: "media", group: "recovery", icon: "media", ko: "미디어 복구", en: "Media Recovery", dko: "복구된 사진 갤러리", den: "Recovered picture gallery", status: "verified" },
  { id: "imaging", group: "recovery", icon: "imaging", ko: "디스크 이미징", en: "Disk Imaging", dko: "불량 섹터 대응 복제·E01", den: "Bad-sector-aware copies, E01", status: "verified", accepts: DISK },
  { id: "hex", group: "recovery", icon: "hex", ko: "Hex·섹터 뷰어", en: "Hex & Sector", dko: "섹터 이동과 구조 템플릿", den: "Sectors with structure templates", status: "verified", accepts: DISK },
  { id: "windows", group: "forensics", icon: "windows", ko: "Windows 포렌식", en: "Windows", dko: "EVTX·레지스트리·LNK·Prefetch·$I", den: "EVTX, registry, LNK, Prefetch, $I", status: "verified", accepts: [...DISK, "evtx", "registry", "lnk", "prefetch"] },
  { id: "linux", group: "forensics", icon: "linux", ko: "Linux 포렌식", en: "Linux", dko: "계정·인증·지속성·저널", den: "Accounts, auth, persistence, journal", status: "verified", accepts: [...DISK, "journal"] },
  { id: "memory", group: "forensics", icon: "memory", ko: "메모리 포렌식", en: "Memory", dko: "Volatility 3·IOC", den: "Volatility 3 and IOCs", status: "verified", accepts: ["memory"] },
  { id: "network", group: "forensics", icon: "network", ko: "네트워크 포렌식", en: "Network", dko: "PCAP 대화·DNS·HTTP·TLS", den: "PCAP conversations, DNS, HTTP, TLS", status: "verified", accepts: ["pcap"] },
  { id: "metadata", group: "forensics", icon: "browser", ko: "브라우저·메타데이터", en: "Browser & Metadata", dko: "방문·다운로드·EXIF/GPS", den: "Visits, downloads, EXIF/GPS", status: "verified", accepts: [...DISK, "sqlite"] },
  { id: "timeline", group: "forensics", icon: "timeline", ko: "타임라인·사건 재구성", en: "Timeline", dko: "모든 출처를 하나의 시간축에", den: "Every source on one time axis", status: "verified" },
  { id: "course", group: "edu", icon: "flag", ko: "루페 아카데미", en: "Loupe Academy", dko: "기초부터 종합 조사까지 차례로", den: "From the basics to a full investigation", status: "impl", href: "#/edu/course" },
  { id: "learn", group: "edu", icon: "learn", ko: "Learning Center", en: "Learning Center", dko: "왜 그렇게 되는가", den: "Why it works", status: "impl", href: "#/edu/learn" },
  { id: "easy", group: "edu", icon: "easy", ko: "Easy Center", en: "Easy Center", dko: "루페와 함께 실제 복구", den: "A real recovery, guided", status: "verified", href: "#/edu/easy" },
  { id: "visual", group: "edu", icon: "visual", ko: "Visual Lab", en: "Visual Lab", dko: "직접 조작하는 시뮬레이션", den: "Hands-on simulations", status: "sim", href: "#/edu/visual" },
  { id: "practice", group: "edu", icon: "practice", ko: "Practice Lab", en: "Practice Lab", dko: "정답이 있는 실제 이미지", den: "Real images with answers", status: "verified", href: "#/edu/practice" },
  { id: "investigation", group: "edu", icon: "investigate", ko: "Investigation Lab", en: "Investigation Lab", dko: "증거로 사건 해결", den: "Solve a case from evidence", status: "verified", href: "#/edu/investigation" },
  { id: "assessment", group: "edu", icon: "assess", ko: "Skill Assessment", en: "Skill Assessment", dko: "설명할 수 있는가", den: "Can you explain it?", status: "impl", href: "#/edu/assessment" },
  { id: "engines", group: "system", icon: "engines", ko: "엔진 상태", en: "Engines", dko: "설치·버전·라이선스", den: "Install, version, license", status: "verified", href: "#/engines" },
];

export const areaHref = (a: Area) => a.href ?? `#/pro/${a.id}`;
export const area = (id: string) => AREAS.find((a) => a.id === id);
