// What the case list shows: one RADS system or all of them, a status, a PID search. The system a
// physician last chose is kept in this browser per account (a thyroid sonographer and a chest CT
// reader are usually different people), and is only where the list starts: every case stays one
// click away, and a PID search looks in every system.
import { radsOf } from "./rads/index.js";
import { systemPicks } from "./rads/pick.js";

export const ALL_SYSTEMS = "all";
const STATUSES = ["draft", "ready", "printed"];

/** The choices of the system box: all systems, then each offered one with its exam and number of cases, the ones
 *  this account used last first (`recent`). */
export function systemOptions(choices, reports, recent = []) {
  const counts = {};
  for (const r of reports) counts[radsOf(r).id] = (counts[radsOf(r).id] ?? 0) + 1;
  return [
    { value: ALL_SYSTEMS, label: "Tất cả hệ", count: reports.length },
    ...systemPicks(choices, recent).map((o) => ({ ...o, count: counts[o.value] ?? 0 })),
  ];
}

/** The systems the list can be filtered by: the live ones, and none at all when only one is live. */
export function systemChoices(systems) {
  const live = (systems ?? []).filter((s) => s.live);
  return live.length > 1 ? live : [];
}

/** Storage key of the system an account last chose (prefs.js). */
export function systemPrefKey(username) {
  return username ? `v2r-list-system:${username}` : "v2r-list-system";
}

/** Where the list starts: the remembered system while it is still offered, else all systems. */
export function startingSystem(stored, choices) {
  return choices.some((s) => s.id === stored) ? stored : ALL_SYSTEMS;
}

/** The system the list shows, before any click: the remembered one, trusted until GET /forms answers
 *  (`systems` from liveSystems, null meanwhile) so the list does not flash every case first. */
export function shownSystem(stored, systems) {
  if (!systems) return stored || ALL_SYSTEMS;
  return startingSystem(stored, systemChoices(systems));
}

const pidDigits = (query) => String(query ?? "").replace(/\D/g, "");

/** A PID being searched: the list then looks in every system, whatever system is chosen. */
export function searchesAllSystems(query) {
  return pidDigits(query) !== "";
}

const inSystem = (report, system) => system === ALL_SYSTEMS || radsOf(report).id === system;

/** The rows to list. A PID search ignores the system, so a patient's cases are never hidden;
 *  the status filter applies either way. `statusOf(report)` gives "draft" | "ready" | "printed". */
export function listedRows(reports, { system, status, query }, statusOf) {
  const q = pidDigits(query);
  return reports
    .filter((r) => (q ? String(r.patient.pid).includes(q) : inSystem(r, system)))
    .filter((r) => status === "all" || statusOf(r) === status);
}

/** Case counts per status button, within the chosen system. */
export function statusCounts(reports, system, statusOf) {
  const counts = { all: 0, ...Object.fromEntries(STATUSES.map((s) => [s, 0])) };
  for (const r of reports) {
    if (!inSystem(r, system)) continue;
    counts.all += 1;
    counts[statusOf(r)] += 1;
  }
  return counts;
}
