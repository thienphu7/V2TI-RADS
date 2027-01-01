// The text editor with formatting (RichText.jsx), loaded when something is edited.
import { useCallback, useEffect, useState } from "react";
import { Spinner } from "./common.jsx";

/** The formatting editor is a file of its own: pages that only show reports do not load it. */
export const loadEditor = () => import("./RichText.jsx").then((m) => m.default);

function useEditorComponent() {
  const [state, setState] = useState({});
  const load = useCallback(() => {
    setState({});
    loadEditor().then((RichText) => setState({ RichText }), () => setState({ failed: true }));
  }, []);
  useEffect(load, [load]);
  return [state, load];
}

export default function FormattedText(props) {
  const [{ RichText, failed }, retry] = useEditorComponent();
  if (RichText) return <RichText {...props} />;
  if (!failed) return <div className="muted small"><Spinner /> Đang mở trình soạn thảo…</div>;
  return (
    <div role="alert">Không tải được trình soạn thảo. Kiểm tra kết nối rồi thử lại.{" "}
      <button type="button" className="link" onClick={retry}>Thử lại</button></div>
  );
}
