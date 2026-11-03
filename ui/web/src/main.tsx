import { createRoot } from "react-dom/client";
import App from "./App";
import "./styles.css";
import { EditProvider } from "./edits";

createRoot(document.getElementById("root")!).render(
  <EditProvider>
    <App />
  </EditProvider>,
);
