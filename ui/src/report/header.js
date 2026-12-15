/** The contact line under the hospital's address on the printed report. Only the numbers the
 *  hospital gives are printed, so an unpublished fax or emergency number leaves no empty label. */
const CONTACTS = [["tel", "Tel"], ["fax", "Fax"], ["hotline", "Hotline"], ["emergency", "EMERGENCY"]];

export function contactLine(header) {
  return CONTACTS
    .map(([key, label]) => [label, String(header?.[key] ?? "").trim()])
    .filter(([, value]) => value)
    .map(([label, value]) => `${label}: ${value}`)
    .join(" · ");
}
