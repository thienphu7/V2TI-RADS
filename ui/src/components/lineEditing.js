// Lists and indent of the lines in the text editor (RichText.jsx): what the buttons, Tab, Enter,
// Backspace and a paste do to whole lines.
import { Extension } from "@tiptap/core";
import { Fragment, Slice } from "@tiptap/pm/model";
import { Plugin } from "@tiptap/pm/state";
import { docToLines, linesToDoc } from "../report/editorDoc.js";
import { withMarkers } from "../report/lines.js";
import { MAX_INDENT, cleanHtml, textToLines } from "../report/paste.js";

/** The lines touched by the selection: [{ node, pos }]. */
function selected(state) {
  const { from, to } = state.selection;
  const lines = [];
  state.doc.nodesBetween(from, to, (node, pos) => { if (node.isTextblock) lines.push({ node, pos }); });
  return lines;
}

export const inList = ({ state }, kind) => selected(state).every(({ node }) => (kind ? node.attrs.list === kind : node.attrs.list));
export const canIndent = ({ state }, by) => selected(state).some(({ node }) => node.attrs.indent + by >= 0 && node.attrs.indent + by <= MAX_INDENT);

/** A command that changes the attributes of the selected lines; false when nothing changes. */
const onLines = (change) => () => ({ tr, state, dispatch }) => {
  const changes = selected(tr).map(({ node, pos }) => ({ pos, was: node.attrs, next: { ...node.attrs, ...change(node.attrs) } }))
    .filter(({ was, next }) => was.list !== next.list || was.indent !== next.indent);
  if (!changes.length) return false;
  if (dispatch) {
    const marks = tr.storedMarks ?? state.storedMarks; // bold turned on before the list button stays on
    changes.forEach(({ pos, next }) => tr.setNodeMarkup(pos, undefined, next));
    tr.setStoredMarks(marks);
  }
  return true;
};

const indentBy = (by) => onLines(({ indent }) => ({ indent: Math.min(Math.max(indent + by, 0), MAX_INDENT) }));
const stepOut = onLines(({ list, indent }) => (list ? { list: null } : { indent: Math.max(indent - 1, 0) }));

/** Text of copied lines, with the numbers they have in the whole text. */
function copiedText(slice, { state }) {
  const { $from } = state.selection;
  const first = $from.index(0);
  const all = withMarkers(docToLines(state.doc.toJSON()));
  const lines = [];
  slice.content.forEach((node, _, i) => {
    const marker = i || !$from.parentOffset ? all[first + i]?.marker : null;
    lines.push("  ".repeat(node.attrs.indent || 0) + (marker ? `${marker} ` : "") + node.textContent);
  });
  return lines.join("\n");
}

export const LineEditing = Extension.create({
  name: "lineEditing",
  addCommands() {
    return {
      toggleList: (kind) => (props) => onLines(() => ({ list: inList(props, kind) ? null : kind }))()(props),
      indentLines: indentBy(1),
      outdentLines: indentBy(-1),
      stepOut,
    };
  },
  addKeyboardShortcuts() {
    const { editor } = this;
    // outside a list Tab moves on to the next control, as everywhere else
    const tab = (command) => () => inList(editor) && (editor.commands[command]() || true);
    return {
      Tab: tab("indentLines"),
      "Shift-Tab": tab("outdentLines"),
      "Mod-Shift-7": () => editor.commands.toggleList("number"),
      "Mod-Shift-8": () => editor.commands.toggleList("bullet"),
      // Enter on an empty item goes one level out, and out of the list at the first level
      Enter: () => {
        const { empty, $from } = editor.state.selection;
        if (!empty || $from.parent.content.size || !$from.parent.attrs.list) return false;
        return $from.parent.attrs.indent ? editor.commands.outdentLines() : editor.commands.stepOut();
      },
      // Backspace at the start of a line first takes its marker, then its indent
      Backspace: () => {
        const { empty, $from } = editor.state.selection;
        return empty && $from.parentOffset === 0 && editor.commands.stepOut();
      },
    };
  },
  addProseMirrorPlugins() {
    const { editor } = this;
    return [new Plugin({
      props: {
        transformPastedHTML: cleanHtml,
        clipboardTextParser: (text) => {
          const { content } = editor.schema.nodeFromJSON(linesToDoc(textToLines(text)));
          return new Slice(Fragment.from(content), 1, 1);
        },
        clipboardTextSerializer: copiedText,
        // pasted into an empty line, the first line keeps its list and indent
        handlePaste: (view, _, slice) => {
          const { selection, tr } = view.state;
          const first = slice.content.firstChild;
          const { parent } = selection.$from;
          if (!first?.isTextblock || parent.content.size || parent.attrs.list || !(first.attrs.list || first.attrs.indent)) return false;
          const at = selection.$from.before();
          tr.replaceSelection(slice).setNodeMarkup(at, undefined, first.attrs);
          view.dispatch(tr.scrollIntoView().setMeta("paste", true).setMeta("uiEvent", "paste"));
          return true;
        },
      },
    })];
  },
});
