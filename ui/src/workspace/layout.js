// The findings column as the server lays it out (GET /field-definitions → layout): which sections
// there are, which rows each shows and when. No RADS system is named here: a section is either a
// fixed group of fields (tab id = section id) or repeated per lesion (tab id `n<server id>`).

const sectionsOf = (defs) => defs?.layout?.sections ?? [];

/** The repeated (per-lesion) section, if the layout has one. */
export function lesionSection(defs) {
  return sectionsOf(defs).find((s) => s.repeat) ?? null;
}

/** Labels of one lesion: the non-mass variant when the lesion is one. */
export function lesionLabels(section, lesion) {
  return lesion?.non_mass && section.non_mass ? { ...section, ...section.non_mass } : section;
}

/** Tabs of the sections rail, in layout order; a repeated section gives one tab per lesion. */
export function findingTabs(report, defs) {
  return sectionsOf(defs).flatMap((s) => {
    if (!s.repeat) return [{ id: s.id, label: s.tab, short: s.short }];
    return (report?.[s.repeat] ?? []).map((n) => {
      const l = lesionLabels(s, n);
      // a lesion with its own Lung-RADS category shows that (not a lower bound, so never "≥")
      if (n.lungrads) {
        return { id: `n${n.id}`, label: `${l.tab} ${n.index}`, short: `${l.short}${n.index}`,
          tr: n.lungrads.category ?? null, provisional: false };
      }
      return { id: `n${n.id}`, label: `${l.tab} ${n.index}`, short: `${l.short}${n.index}`,
        tr: n.assessment?.tr_level, provisional: n.assessment?.tr_status !== "complete" };
    });
  });
}

/** The tab a field path is edited in, or null. */
export function tabFor(path, defs) {
  if (!path) return null;
  const m = path.match(/^nodules\.(\d+)\./);
  if (m) return lesionSection(defs) ? `n${m[1]}` : null;
  const s = sectionsOf(defs).find((x) => (x.prefixes ?? []).some((p) => path.startsWith(p)));
  return s ? s.id : null;
}

const hasValue = (fs) => fs?.value !== null && fs?.value !== undefined && fs?.value !== ""
  && !(Array.isArray(fs.value) && !fs.value.length);

/** Whether a row shows: always without `show_if`, else when any condition holds. `base` turns a
 *  lesion-relative path into a field path ("nodules.3."). */
export function rowShows(row, { fields, templateKind, base = "" }) {
  if (!row.show_if?.length) return true;
  return row.show_if.some((c) => {
    if (c.has_value) return hasValue(fields[base + c.has_value]);
    if (c.template_kind) return c.template_kind === templateKind;
    if (c.equals) return fields[base + c.equals.path]?.value === c.equals.value;
    return false;
  });
}

/** The rows a section shows now, as { path, key } (field path, field-definition key). */
export function sectionRows(section, { fields, templateKind, lesion }) {
  if (section.repeat) {
    const base = `${section.repeat}.${lesion.id}.`;
    return lesionLabels(section, lesion).rows
      .filter((r) => rowShows(r, { fields, templateKind, base }))
      .map((r) => ({ path: base + r.path, key: section.def_prefix + r.path }));
  }
  return section.rows.filter((r) => rowShows(r, { fields, templateKind })).map((r) => ({ path: r.path, key: r.path }));
}

/** Checklist messages start with the lesion's name ("Nốt 2: ..."); under its own tab that is noise. */
export function stripLesionName(message, defs) {
  const s = lesionSection(defs);
  if (!s) return message;
  const names = [s.tab, s.non_mass?.tab].filter(Boolean).map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  return message.replace(new RegExp(`^(${names.join("|")}) \\d+: `), "");
}
