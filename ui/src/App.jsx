// Hash router: #/ (landing), #/cases, #/cases/<id>, #/cases/<id>/preview.
import { useEffect, useState } from "react";
import CaseList from "./views/CaseList.jsx";
import Landing from "./views/Landing.jsx";
import Preview from "./views/Preview.jsx";
import Workspace from "./views/Workspace.jsx";

function useHash() {
  const [hash, setHash] = useState(location.hash || "#/");
  useEffect(() => {
    const onChange = () => setHash(location.hash || "#/");
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return hash;
}

export function navigate(hash) {
  location.hash = hash;
}

export default function App() {
  const hash = useHash();
  const preview = hash.match(/^#\/cases\/([\w-]+)\/preview(\/history)?$/);
  if (preview) return <Preview key={hash} id={preview[1]} fromHistory={Boolean(preview[2])} />;
  const ws = hash.match(/^#\/cases\/([\w-]+)$/);
  if (ws) return <Workspace key={ws[1]} id={ws[1]} />;
  if (hash.startsWith("#/cases")) return <CaseList />;
  return <Landing />;
}
