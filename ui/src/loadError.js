// What a screen says when it could not load. The server's own text for a missing case is English and names
// an internal id, and a dead connection gives the browser's text; both are replaced.
export function loadError(err) {
  if (err?.status === 404) return "Không tìm thấy ca này. Ca có thể đã bị xóa hoặc đường dẫn không đúng.";
  if (!err?.status || err.status >= 500) return "Không kết nối được máy chủ. Kiểm tra mạng rồi thử lại.";
  return err.message;
}
