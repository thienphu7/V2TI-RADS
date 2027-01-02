// What a system made from its form pack (backend PackSystem) tells the shared UI besides its own texts.
import { capitalize } from "../../util.js";

const FREE_TEXT = "custom";

/** A system of the list in ../index.js: its texts, forms and colours, with the parts every pack shares.
 *  `orders` gives an order name per form where the forms of a system differ (ultrasound, mammography). */
export const packSystem = (texts) => ({
  live: false, customTemplates: true, examCategory: true, lesion: "tổn thương",
  ...texts,
  template: {
    heading: "title",
    hint: "Mục đã tắt vẫn được in khi có dấu hiệu được đọc hoặc nhập.",
    newBlock: { title: "Ghi chú" },
    phraseLabels: (defs) => Object.fromEntries(Object.entries(defs.default_labels ?? {}).map(([key, label]) => [key, capitalize(label)])),
    /** The sentence of a section is kept in its block; the normal conclusion in `phrases`. */
    phrasesOf: (template, defs) => ({
      ...defs.default_phrases, ...template.phrases,
      ...Object.fromEntries(template.blocks.filter((b) => b.id && b.default_phrase).map((b) => [b.id, b.default_phrase])),
    }),
    /** Only what was reworded is sent, so a later wording of the pack reaches the other sentences. */
    toSave: (body, defs) => {
      const own = (key) => {
        const text = body.phrases[key]?.trim();
        return text && text !== defs.default_phrases?.[key] ? text : null;
      };
      const sections = new Set(body.blocks.map((b) => b.id).filter(Boolean));
      const rest = Object.keys(defs.default_phrases ?? {}).filter((key) => !sections.has(key) && own(key));
      return {
        ...body,
        blocks: body.blocks.filter((b) => b.type !== FREE_TEXT || b.text?.trim())
          .map((b) => (b.id ? { ...b, default_phrase: own(b.id) } : b)),
        phrases: Object.fromEntries(rest.map((key) => [key, own(key)])),
      };
    },
  },
  /** The category of one lesion; `name` is that of the system, so it is asked with the report. */
  lesionLevel: (n) => (n.result ? {
    tr: n.result.category ?? null, provisional: false,
    label: n.result.category ? `${texts.name} ${n.result.category}` : null,
  } : null),
});
