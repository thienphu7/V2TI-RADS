// The mark of a RADS system, the same wherever a case is shown: its name in one quiet colour. Systems are told
// apart by the name and never by colour, which in this app means suspicion level or case status.
import { radsOf, versionOf } from "../rads/index.js";

/** `withVersion`: also the version of the standard, where the physician scores or signs. */
export default function RadsChip({ report, withVersion = false }) {
  const rads = radsOf(report);
  const version = versionOf(report);
  return (
    <span className="rads-chip" title={`${rads.standard} ${version} · ${rads.modality} ${rads.exam.toLowerCase()}`}>
      {rads.name}{withVersion && <span className="rads-ver">{version}</span>}
    </span>
  );
}
