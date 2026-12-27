// VoiceBrief's API client, adapted for same-origin requests with no accounts.
export async function apiClient(path, body) {
  const multipart = body instanceof FormData;
  const res = await fetch("/api/sessions" + path, {
    method: "POST",
    headers: multipart || !body ? {} : { "Content-Type": "application/json" },
    body: multipart ? body : JSON.stringify(body),
    signal: AbortSignal.timeout(60000),
  });
  if (!res.ok) {
    const error = await res.json().catch(() => ({}));
    const detail = Array.isArray(error.detail)
      ? error.detail
          .map((d) => d.msg)
          .filter(Boolean)
          .join("; ")
      : error.detail;
    throw new Error(detail || "Request failed. Please try again.");
  }
  return res.json();
}
