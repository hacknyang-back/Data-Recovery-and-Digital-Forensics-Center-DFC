/** 루페 (Loupe), the DFC cat: the round picture of Loupe's card on the HackNyang home page (docs/brand/PROVENANCE.md).
 * The picture is one; a mood only names what the text beside it says, and "scan" gently tilts it (styles/app.css). */
import loupe from "./loupe-300.png";

export type Mood = "idle" | "scan" | "found" | "lost" | "think";

export function Cat({ mood = "idle", size, title, className = "cat" }: { mood?: Mood; size?: number; title?: string; className?: string }) {
  return <img className={className} data-mood={mood} src={loupe} width={size} height={size} alt={title ?? "루페 (DFC cat)"} title={title} />;
}
