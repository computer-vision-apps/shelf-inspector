import { useCallback, useEffect, useRef, useState } from "react";
import { inspections, request, RequestError, waitForInspection } from "./api";
import { errorText } from "./content";
import type { Catalog, Report, ReviewPayload, SavedInspection, StartPayload } from "./types";

export type AppState = "idle" | "loading" | "running" | "ready" | "saved" | "deleted";

export const queryId = (): string | null => new URL(location.href).searchParams.get("inspection");

export function remember(id: string | null): void {
  const url = new URL(location.href);
  if (id) url.searchParams.set("inspection", id);
  else url.searchParams.delete("inspection");
  history.replaceState(null, "", url);
}

async function listSaved(signal?: AbortSignal): Promise<SavedInspection[]> {
  await request("/api/v1/session", "GET", undefined, signal);
  return request<SavedInspection[]>(inspections, "GET", undefined, signal);
}

async function readyReport(id: string, signal: AbortSignal): Promise<Report> {
  const result = await waitForInspection(id, signal);
  if (result.status === "failed") throw new RequestError(result.error ?? "request");
  return result;
}

/** Owns the open inspection, the saved list and the catalog. */
export function useInspection() {
  const [report, setReport] = useState<Report | null>(null);
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [saved, setSaved] = useState<SavedInspection[]>([]);
  const [state, setState] = useState<AppState>(() => queryId() ? "loading" : "idle");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const operation = useRef<AbortController | null>(null);

  const fetchReport = useCallback((id: string, controller: AbortController): Promise<boolean> =>
    readyReport(id, controller.signal).then((result) => {
      setReport(result);
      setState("ready");
      return true;
    }, (problem: unknown) => {
      if (!controller.signal.aborted) {
        setState("idle");
        setError(errorText(problem));
      }
      return false;
    }), []);

  const load = useCallback((id: string): Promise<boolean> => {
    operation.current?.abort();
    const controller = new AbortController();
    operation.current = controller;
    setState("loading");
    setError("");
    return fetchReport(id, controller);
  }, [fetchReport]);

  const refreshSaved = useCallback((signal?: AbortSignal) => listSaved(signal).then(setSaved, (problem: unknown) => {
    if (!signal?.aborted) setError(errorText(problem));
  }), []);

  useEffect(() => {
    const controller = new AbortController();
    const fail = (problem: unknown) => { if (!controller.signal.aborted) setError(errorText(problem)); };
    request<Catalog>("/api/v1/catalog", "GET", undefined, controller.signal).then(setCatalog, fail);
    listSaved(controller.signal).then(setSaved, fail);
    const id = queryId();
    if (id) {
      operation.current = controller;
      void fetchReport(id, controller);
    }
    return () => {
      controller.abort();
      operation.current?.abort();
    };
  }, [fetchReport]);

  return { report, setReport, catalog, saved, state, setState, error, setError, busy, setBusy, load, refreshSaved };
}

export type InspectionState = ReturnType<typeof useInspection>;

export async function start(app: InspectionState, input: StartPayload): Promise<boolean> {
  app.setError("");
  app.setState("running");
  try {
    const pending = await request<{ id: string }>(inspections, "POST", input);
    remember(pending.id);
    app.setReport(null);
    const ready = await app.load(pending.id);
    await app.refreshSaved();
    return ready;
  } catch (problem) {
    app.setState(app.report ? "ready" : "idle");
    throw problem;
  }
}

export function open(app: InspectionState, id: string): void {
  remember(id);
  app.setReport(null);
  void app.load(id);
}

async function reloadAfterConflict(app: InspectionState, base: string, problem: unknown): Promise<boolean> {
  if (!(problem instanceof RequestError && problem.message === "review-conflict")) return true;
  try {
    app.setReport(await request<Report>(base));
    return true;
  } catch (reloadProblem) {
    app.setError(errorText(reloadProblem));
    return false;
  }
}

/** Saves a review or deletes the open inspection. A stale review reloads the latest version first. */
export async function change(app: InspectionState, method: "PATCH" | "DELETE", path: string,
  payload?: ReviewPayload): Promise<void> {
  if (!app.report) return;
  app.setBusy(true);
  app.setError("");
  const base = inspections + "/" + app.report.id;
  try {
    const result = await request<Report | undefined>(base + path, method, payload);
    if (method === "DELETE") {
      remember(null);
      app.setReport(null);
      app.setState("deleted");
      await app.refreshSaved();
    } else if (result) {
      app.setReport(result);
      app.setState("saved");
    }
  } catch (problem) {
    if (await reloadAfterConflict(app, base, problem)) app.setError(errorText(problem));
  } finally {
    app.setBusy(false);
  }
}
