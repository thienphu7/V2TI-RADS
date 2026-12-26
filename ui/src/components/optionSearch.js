// Search inside a long dropdown: case and Vietnamese marks do not matter ("phoi" finds "phổi").

const plain = (text) => String(text ?? "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/gi, "d").toLowerCase();

/** From this many choices on, a dropdown shows a search box. */
export const SEARCH_FROM = 8;

/** The options whose label, detail or heading contains every word of the query, in their order. */
export function searchOptions(options, query) {
  const words = plain(query).split(/\s+/).filter(Boolean);
  return options.filter((o) => {
    const text = plain(`${o.label} ${o.detail ?? ""} ${o.group ?? ""}`);
    return words.every((w) => text.includes(w));
  });
}
