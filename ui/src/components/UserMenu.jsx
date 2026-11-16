// Account menu: who is signed in, the privacy page (consent), sign-out.
import { useRef } from "react";
import { navigate } from "../App.jsx";
import { signOut, useSession } from "../auth.js";
import { Icon } from "./common.jsx";
import "../views/auth.css";

export default function UserMenu() {
  const { user } = useSession();
  const ref = useRef(null);
  if (!user) return null;
  const go = (hash) => () => {
    ref.current.open = false;
    navigate(hash);
  };
  return (
    <details className="um" ref={ref}>
      <summary className="btn ghost" aria-label={`Tài khoản ${user.full_name}`}>
        <Icon name="user" /><span className="um-name">{user.full_name}</span>
      </summary>
      <div className="um-menu">
        <small>{user.username}</small>
        <button onClick={go("#/privacy")}>Quyền riêng tư và giọng nói</button>
        <button onClick={signOut}>Đăng xuất</button>
      </div>
    </details>
  );
}
