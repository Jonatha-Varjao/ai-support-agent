export class ApiError extends Error {
  constructor(public status: number, public detail: string) {
    super(detail);
  }
}

export function toQuery(
  params: Record<string, string | number | boolean | null | undefined>,
): string {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") continue;
    query.set(key, String(value));
  }
  const text = query.toString();
  return text ? `?${text}` : "";
}

export async function throwApiError(res: Response): Promise<never> {
  if (res.status === 401) {
    window.dispatchEvent(new CustomEvent("auth:expired"));
  }
  const body = await res.json().catch(() => ({ detail: res.statusText }));
  throw new ApiError(res.status, body.detail ?? res.statusText);
}

export async function apiFetch<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Content-Type", "application/json");
  const res = await fetch(path, {
    ...init,
    headers,
    credentials: "include",
  });
  if (!res.ok) await throwApiError(res);
  if (res.status === 204) {
    // oxlint-disable-next-line typescript/no-unsafe-type-assertion
    return undefined as T;
  }
  // oxlint-disable-next-line typescript/no-unsafe-type-assertion
  return res.json() as Promise<T>;
}
