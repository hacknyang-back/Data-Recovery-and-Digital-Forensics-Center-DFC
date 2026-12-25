/** The four looks (HackNyang Shared Foundation 1.3.0). Classic and Ember are part of the page; Arena and One screen are one file each,
 * put on top of Ember and of Classic, and loaded only for who picks them. <html data-design> is the layout, <html data-skin> the look on it. */
import arena from "./styles/look-arena.css?url";
import dense from "./styles/look-dense.css?url";

export type Look = "classic" | "ember" | "arena" | "dense";
export const LOOKS: { id: Look; name: [string, string]; note: [string, string] }[] = [
  { id: "classic", name: ["클래식", "Classic"], note: ["밝은 메뉴와 카드. 처음 열면 이 모습", "Light menu and cards. The first look"] },
  { id: "ember", name: ["Ember", "Ember"], note: ["어두운 메뉴와 둥근 카드", "Dark menu, round cards"] },
  { id: "arena", name: ["아레나", "Arena"], note: ["각진 카드와 굵은 제목", "Angular cards, bold headings"] },
  { id: "dense", name: ["한 화면", "One screen"], note: ["간격을 줄여 한꺼번에 보기", "Everything closer together"] },
];
const SKINS: Partial<Record<Look, [layout: string, file: string]>> = { arena: ["ember", arena], dense: ["classic", dense] };

/** What an earlier version or this one stored under dfc.design; anything else is Classic. */
export function savedLook(): Look {
  let s = localStorage.getItem("dfc.design") ?? "";
  try { s = JSON.parse(s); } catch { /* stored plain since 0.3.1 */ }
  return LOOKS.find((l) => l.id === s)?.id ?? "classic";
}

let turn = 0;  // of two picks in a row the later one counts
/** Put a look on the page. False when its file did not come within five seconds: the page then stays as it was. Null when another look
 * was picked while this one was loading. */
export async function wear(id: Look): Promise<boolean | null> {
  const mine = ++turn, d = document.documentElement.dataset, skin = SKINS[id];
  let link: HTMLLinkElement | null = null;
  if (skin && d.skin !== id) {
    link = Object.assign(document.createElement("link"), { rel: "stylesheet", href: skin[1] });
    link.dataset.look = id;
    const came = await new Promise<boolean>((done) => {
      link!.onload = () => done(true);
      link!.onerror = () => done(false);
      setTimeout(done, 5000, false);
      document.head.append(link!);  // its rules wait for data-skin: nothing changes yet
    });
    if (!came || mine !== turn) { link.remove(); return mine === turn ? false : null; }
  }
  d.design = skin ? skin[0] : id;
  if (skin) d.skin = id; else delete d.skin;
  document.querySelectorAll<HTMLElement>("link[data-look]").forEach((l) => { if (l !== link && l.dataset.look !== d.skin) l.remove(); });
  return true;
}

/** The part of a look that is always there. */
export const layoutOf = (id: Look) => (SKINS[id]?.[0] ?? id) as Look;
/** The look the page has now. */
export const worn = () => (document.documentElement.dataset.skin ?? document.documentElement.dataset.design ?? "classic") as Look;
