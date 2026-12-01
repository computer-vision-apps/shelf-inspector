import type { Report } from "./types";

export const inspections = "/api/v1/shelf-inspections";

type Method = "GET" | "POST" | "PATCH" | "DELETE";

/** Thrown for any failed request; `message` is the server's stable error code, or "request". */
export class RequestError extends Error {}

async function errorCode(response: Response): Promise<string> {
  try {
    const body: unknown = await response.json();
    if (body && typeof body === "object" && "code" in body && typeof body.code === "string") return body.code;
  } catch {
    // A body that is not JSON carries no error code.
  }
  return "request";
}

export async function request<T>(url: string, method: Method = "GET", payload?: unknown,
  signal?: AbortSignal): Promise<T> {
  const timeout = AbortSignal.timeout(20_000);
  const bounded = signal ? AbortSignal.any([signal, timeout]) : timeout;
  const response = await fetch(url, {
    method, signal: bounded, cache: "no-store",
    ...(payload !== undefined && { headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) }),
  });
  if (!response.ok) throw new RequestError(await errorCode(response));
  return (response.status === 204 ? undefined : await response.json()) as T;
}

export async function waitForInspection(id: string, signal: AbortSignal): Promise<Report> {
  // The product detector can take half a minute on a slow CPU; the facing scorers answer in milliseconds.
  const deadline = AbortSignal.any([signal, AbortSignal.timeout(120_000)]);
  while (!deadline.aborted) {
    const report = await request<Report>(inspections + "/" + id, "GET", undefined, deadline);
    if (report.status !== "pending") return report;
    await new Promise((resolve) => setTimeout(resolve, 400));
  }
  throw new RequestError("request");
}
