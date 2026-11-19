// Account menu: who is signed in, the privacy page (consent), sign-out.
import { useEffect, useRef, useState } from "react";
import { navigate } from "../App.jsx";
import { signOut, useSession } from "../auth.js";
import { Icon } from "./common.jsx";
import "../views/auth.css";

/** Initials for the avatar: last two words of a Vietnamese name ("Lê Hoàng Thiên Phú" -> "TP"). */
function initials(fullName) {
  const words = fullName.trim().split(/\s+/).filter(Boolean);
  return words.slice(-2).map((w) => w[0].toUpperCase()).join("") || "?";
}

export default function UserMenu() {
  const { user } = useSession();
  const [open, setOpen] = useState(false);
  const ref = useRef(null);

  // the menu closes on a click elsewhere and on Esc, like the app's other popovers
  useEffect(() => {
    if (!open) return undefined;
    const onDown = (e) => { if (!ref.current?.contains(e.target)) setOpen(false); };
    const onKey = (e) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("pointerdown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  if (!user) return null;
  const go = (hash) => () => {
    setOpen(false);
    navigate(hash);
  };
  const avatar = initials(user.full_name);
  return (
    <div className={`um${open ? " open" : ""}`} ref={ref}>
      <button type="button" className="um-trigger" onClick={() => setOpen(!open)} aria-haspopup="menu"
        aria-expanded={open} aria-label={`Tài khoản ${user.full_name}`}>
        <span className="um-avatar" aria-hidden="true">{avatar}</span>
        <span className="um-name">{user.full_name}</span>
        <Icon name="chevron" size={16} />
      </button>
      {open && (
        <div className="um-menu" role="menu">
          <div className="um-who">
            <span className="um-avatar lg" aria-hidden="true">{avatar}</span>
            <div><b>{user.full_name}</b><small>@{user.username}</small></div>
          </div>
          <button type="button" role="menuitem" className="um-item" onClick={go("#/privacy")}>
            <Icon name="shield" /> Quyền riêng tư và giọng nói
          </button>
          <button type="button" role="menuitem" className="um-item out" onClick={signOut}>
            <Icon name="logout" /> Đăng xuất
          </button>
        </div>
      )}
    </div>
  );
}
