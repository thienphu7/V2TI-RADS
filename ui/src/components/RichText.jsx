// A small text editor with basic formatting, on Tiptap. It reads and gives report lines (report/editorDoc.js),
// never HTML. Loaded only when something is edited (FormattedText.jsx).
import { Extension } from "@tiptap/core";
import { Bold } from "@tiptap/extension-bold";
import { Document } from "@tiptap/extension-document";
import { Italic } from "@tiptap/extension-italic";
import { Paragraph } from "@tiptap/extension-paragraph";
import { Text } from "@tiptap/extension-text";
import { Underline } from "@tiptap/extension-underline";
import { UndoRedo } from "@tiptap/extensions/undo-redo";
import { Plugin } from "@tiptap/pm/state";
import { Decoration, DecorationSet } from "@tiptap/pm/view";
import { EditorContent, useEditor, useEditorState } from "@tiptap/react";
import { useRef } from "react";
import { docToLines, linesToDoc } from "../report/editorDoc.js";
import { withMarkers } from "../report/lines.js";
import { MAX_INDENT } from "../report/paste.js";
import { Icon } from "./common.jsx";
import { LineEditing, canIndent, inList } from "./lineEditing.js";

/** A report line: a paragraph with an indent and, in a list, its kind. */
const Line = Paragraph.extend({
  addAttributes() {
    return {
      indent: {
        default: 0,
        parseHTML: (el) => Math.min(Math.max(Math.trunc(Number(el.dataset.indent)) || 0, 0), MAX_INDENT),
        renderHTML: ({ indent }) => (indent ? { "data-indent": indent, style: `--indent: ${indent}` } : {}),
      },
      list: {
        default: null,
        parseHTML: (el) => (["bullet", "number"].includes(el.dataset.list) ? el.dataset.list : null),
        renderHTML: ({ list }) => (list ? { "data-list": list } : {}),
      },
    };
  },
  addKeyboardShortcuts() {
    return {
      "Shift-Enter": () => this.editor.commands.splitBlock(),
      // the text, not the document around it: what is typed over a selected document loses its formatting
      "Mod-a": () => this.editor.commands.setTextSelection({ from: 1, to: this.editor.state.doc.content.size - 1 }),
    };
  },
});

/** Shows the marker of each list line; it is counted, not typed, so it is no part of the text. */
const Markers = Extension.create({
  name: "markers",
  addProseMirrorPlugins() {
    return [new Plugin({
      props: {
        decorations({ doc }) {
          const shown = [];
          const lines = withMarkers(docToLines(doc.toJSON()));
          doc.forEach((node, pos, i) => {
            if (lines[i].marker) shown.push(Decoration.node(pos, pos + node.nodeSize, { "data-marker": lines[i].marker }));
          });
          return DecorationSet.create(doc, shown);
        },
      },
    })];
  },
});

const EXTENSIONS = [Document, Line, Text, Bold, Italic, Underline, UndoRedo, Markers, LineEditing];

const mark = (name) => ({ run: (c) => c.toggleMark(name), active: (e) => e.isActive(name) });
const list = (kind) => ({ run: (c) => c.toggleList(kind), active: (e) => inList(e, kind) });
const TOOLS = [
  { label: "Đậm", keys: "Ctrl+B", face: <b>B</b>, ...mark("bold") },
  { label: "Nghiêng", keys: "Ctrl+I", face: <i>I</i>, ...mark("italic") },
  { label: "Gạch chân", keys: "Ctrl+U", face: <u>U</u>, ...mark("underline") },
  { label: "Danh sách dấu chấm", keys: "Ctrl+Shift+8", icon: "bullets", ...list("bullet") },
  { label: "Danh sách số", keys: "Ctrl+Shift+7", icon: "numbers", ...list("number") },
  { label: "Giảm thụt lề", keys: "Shift+Tab trong danh sách", icon: "outdent", run: (c) => c.outdentLines(), able: (e) => canIndent(e, -1) },
  { label: "Tăng thụt lề", keys: "Tab trong danh sách", icon: "indent", run: (c) => c.indentLines(), able: (e) => canIndent(e, 1) },
  { label: "Xóa định dạng", icon: "eraser", run: (c) => c.unsetAllMarks() },
  { label: "Hoàn tác", keys: "Ctrl+Z", icon: "undo", run: (c) => c.undo(), able: (e) => e.can().undo() },
  { label: "Làm lại", keys: "Ctrl+Y", icon: "redo", run: (c) => c.redo(), able: (e) => e.can().redo() },
];

function Toolbar({ editor }) {
  const states = useEditorState({
    editor,
    selector: ({ editor: e }) => TOOLS.map((t) => ({ on: t.active?.(e), off: t.able ? !t.able(e) : false })),
  });
  return (
    <div className="rt-tools" role="toolbar" aria-label="Định dạng">
      {TOOLS.map((t, i) => (
        <button key={t.label} type="button" aria-label={t.label} title={t.keys ? `${t.label} (${t.keys})` : t.label}
          aria-pressed={t.active ? Boolean(states[i].on) : undefined} disabled={states[i].off}
          onMouseDown={(e) => e.preventDefault() /* the text keeps its selection */}
          onClick={() => t.run(editor.chain().focus()).run()}>
          {t.face ?? <Icon name={t.icon} size={16} />}
        </button>
      ))}
    </div>
  );
}

/** Selects one line and brings it into view: the editor was opened from a right click on it. */
function selectLine(editor, index) {
  const { doc } = editor.state;
  const n = Math.min(index, doc.childCount - 1);
  let pos = 1;
  for (let i = 0; i < n; i += 1) pos += doc.child(i).nodeSize;
  const text = doc.child(n).textContent;
  editor.commands.setTextSelection({ from: pos + text.length - text.trimStart().length, to: pos + text.length });
  editor.commands.focus(null, { scrollIntoView: false });
  editor.view.dom.children[n]?.scrollIntoView({ block: "center" });
}

export default function RichText({ lines, label, onChange, onSave, onCancel, autoFocus = true, focusLine = null, big = false }) {
  const on = useRef({});
  on.current = { onChange, onSave, onCancel };
  const editor = useEditor({
    extensions: EXTENSIONS,
    content: linesToDoc(lines),
    enableInputRules: false, // what is typed stays as typed: "**" and "1." are text
    enablePasteRules: false,
    editorProps: {
      attributes: { role: "textbox", "aria-multiline": "true", "aria-label": label, spellcheck: "false", class: big ? "rt-text big" : "rt-text" },
      // with nothing of its own to cancel, Esc is for the dialog around the editor
      handleDOMEvents: { keydown: (_, e) => e.key === "Escape" && !on.current.onCancel },
      handleKeyDown: (_, e) => {
        if (e.isComposing || e.keyCode === 229) return false; // the key belongs to the input method
        if (e.key === "Escape" && on.current.onCancel) { on.current.onCancel(); return true; }
        if (e.key === "Enter" && (e.ctrlKey || e.metaKey) && on.current.onSave) { on.current.onSave(); return true; }
        return false;
      },
    },
    onCreate: ({ editor: e }) => {
      if (focusLine !== null) selectLine(e, focusLine);
      else if (autoFocus) e.commands.focus("start");
    },
    onUpdate: ({ editor: e }) => on.current.onChange(docToLines(e.getJSON())),
  });
  return <div className="rt"><Toolbar editor={editor} /><EditorContent editor={editor} /></div>;
}
