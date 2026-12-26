// A screen that could not load says why and offers the next step, instead of "loading" forever.
import { loadError } from "../loadError.js";

export default function LoadFailed({ error, onRetry, children }) {
  return (
    <div className="load-failed" role="alert">
      <p>{loadError(error)}</p>
      <div>
        {error?.status !== 404 && <button type="button" className="btn primary" onClick={onRetry}>Thử lại</button>}
        {children}
      </div>
    </div>
  );
}
