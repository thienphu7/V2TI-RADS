export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}
export async function request<T>(
  path: string,
  method = "GET",
  body?: unknown,
): Promise<T> {
  const response = await fetch(`/api/demo${path}`, {
    method,
    headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
    signal: AbortSignal.timeout(15000),
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    throw new ApiError(
      response.status,
      typeof payload.detail === "string"
        ? payload.detail
        : "Không thể thực hiện thao tác. Hãy thử lại.",
    );
  }
  return response.json() as Promise<T>;
}
export function download(text: string, filename: string, json = false) {
  const url = URL.createObjectURL(
    new Blob([text], {
      type: json
        ? "application/json;charset=utf-8"
        : "text/plain;charset=utf-8",
    }),
  );
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function triggerPdfDownload(caseId: string, revision: number | string) {
  const prevTitle = typeof document !== "undefined" ? document.title : "";
  if (typeof document !== "undefined") {
    document.title = `${caseId}-v${revision}-phieu-sieu-am-a4`;
  }
  if (typeof window !== "undefined" && typeof window.print === "function") {
    window.print();
  }
  setTimeout(() => {
    if (typeof document !== "undefined") {
      document.title = prevTitle;
    }
  }, 1000);
}
