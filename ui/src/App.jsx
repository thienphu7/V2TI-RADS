// Hash router: #/ (landing), #/login, #/signup, #/privacy, #/cases, #/cases/<id>, #/cases/<id>/preview.
// Everything but the landing page needs a signed-in user who has answered the consent screen.
import { useEffect, useState } from "react";
import { loadSession, useSession } from "./auth.js";
import Auth, { SessionSplash } from "./views/Auth.jsx";
import CaseList from "./views/CaseList.jsx";
import Consent from "./views/Consent.jsx";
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
  const session = useSession();
  useEffect(() => { loadSession(); }, []);
  const authPage = hash === "#/login" || hash === "#/signup";
  // signed in on a sign-in page: go on to the case list (the consent screen comes first if owed)
  useEffect(() => {
    if (session.status === "in" && authPage && !session.consentPending) navigate("#/cases");
  }, [session, authPage]);

  if (session.status === "loading") return <SessionSplash />;
  if (session.status === "error") return <SessionSplash failed onRetry={loadSession} />;
  if (hash === "#/" || hash === "") return <Landing />;
  // a protected page keeps its address while signed out, so signing in lands on it
  if (!session.user) return <Auth key={hash} mode={hash === "#/signup" ? "signup" : "login"} />;
  if (session.consentPending) return <Consent user={session.user} gate />;
  if (hash === "#/privacy") return <Consent user={session.user} />;

  const preview = hash.match(/^#\/cases\/([\w-]+)\/preview(\/history)?$/);
  if (preview) return <Preview key={hash} id={preview[1]} fromHistory={Boolean(preview[2])} />;
  const ws = hash.match(/^#\/cases\/([\w-]+)$/);
  if (ws) return <Workspace key={ws[1]} id={ws[1]} />;
  if (hash.startsWith("#/cases")) return <CaseList />;
  return authPage ? <SessionSplash /> : <Landing />;
}
