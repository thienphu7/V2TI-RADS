// Picking a RADS system when there are many: a physician uses one to three of them, so those used last come
// first, and a long list is headed by body region. Kept in this browser per account, like the list's system.
import { SEARCH_FROM } from "../components/optionSearch.js";

const KEEP = 3;
const RECENT = "Dùng gần đây";
const OTHER = "Khác";

/** Storage key (prefs.js) of the systems an account opened cases with. */
export function recentKey(username) {
  return username ? `v2r-recent-systems:${username}` : "v2r-recent-systems";
}

/** The stored text as system ids, newest first. */
export function recentSystems(stored) {
  return String(stored ?? "").split(",").filter(Boolean);
}

/** The text to store after a case was opened with `id`. */
export function remember(stored, id) {
  return [id, ...recentSystems(stored).filter((x) => x !== id)].slice(0, KEEP).join(",");
}

/** The live systems as dropdown options: the recent ones, then the rest in their order, or by body region
 *  (`group`) once the list is long enough to be searched. Systems no case can be opened with are left out. */
export function systemPicks(systems, recent) {
  const live = systems.filter((s) => s.live);
  const long = live.length >= SEARCH_FROM;
  const first = recent.map((id) => live.find((s) => s.id === id)).filter(Boolean);
  let rest = live.filter((s) => !first.includes(s));
  if (long) {
    const regions = [...new Set(live.map((s) => s.region).filter(Boolean)), undefined];
    rest = regions.flatMap((r) => rest.filter((s) => s.region === r));
  }
  const option = (s, group) => ({
    value: s.id, label: s.name, detail: `${s.modality} · ${s.exam}`, ...(long ? { group } : {}),
  });
  return [...first.map((s) => option(s, RECENT)), ...rest.map((s) => option(s, s.region ?? OTHER))];
}

/** The system a new case starts on: the one the list shows, else the last one used that is still offered
 *  (`systems` null: not answered yet), else null for the default. */
export function startSystem(shown, recent, systems) {
  if (shown) return shown;
  return recent.find((id) => !systems || systems.some((s) => s.id === id && s.live)) ?? null;
}
