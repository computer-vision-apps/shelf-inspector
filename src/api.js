export const inspections = "/api/v1/shelf-inspections";

export async function request(url, method = "GET", payload, signal) {
  const timeout = AbortSignal.timeout(20_000);
  const bounded = signal ? AbortSignal.any([signal, timeout]) : timeout;
  const response = await fetch(url, {
    method, signal: bounded, cache: "no-store",
    ...(payload && { headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) })
  });
  if (!response.ok) {
    const result = await response.json().catch(() => ({}));
    throw new Error(result.code ?? "request");
  }
  return response.status === 204 ? undefined : response.json();
}

export async function waitForInspection(id, signal) {
  const deadline = AbortSignal.any([signal, AbortSignal.timeout(15_000)]);
  while (!deadline.aborted) {
    const report = await request(inspections + "/" + id, "GET", undefined, deadline);
    if (report.status !== "pending") return report;
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  throw new Error("request");
}
