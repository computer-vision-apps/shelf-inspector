import { useCallback, useEffect, useRef, useState } from "react";
import { inspections, request, RequestError, waitForInspection } from "./api";
import { isCatalog } from "./catalog";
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

/** Marks each new request of one kind, so an older answer that arrives late is ignored. */
function useLatest() {
  const latest = useRef(0);
  return useCallback(() => {
    const ticket = ++latest.current;
    return () => ticket === latest.current;
  }, []);
}

/** The catalog, loaded and retried independently of any inspection. */
function useCatalog() {
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [catalogError, setCatalogError] = useState("");
  const [catalogChecking, setChecking] = useState(false);
  const [catalogRecovered, setRecovered] = useState(false);
  const begin = useLatest();

  const refreshCatalog = useCallback((signal?: AbortSignal) => {
    const current = begin();
    return request<unknown>("/api/v1/catalog", "GET", undefined, signal).then((body) => {
      if (!isCatalog(body)) throw new RequestError("request");
      if (current()) {
        setCatalog(body);
        setCatalogError("");
      }
    }).catch((problem: unknown) => {
      if (current() && !signal?.aborted) setCatalogError(errorText(problem));
      throw problem;
    });
  }, [begin]);

  const retryCatalog = useCallback(async () => {
    setChecking(true);
    setCatalogError("");
    try {
      await refreshCatalog();
      setRecovered(true);
    } catch {
      // The message is already shown beside the retry control.
    } finally {
      setChecking(false);
    }
  }, [refreshCatalog]);

  return { catalog, catalogError, catalogChecking, catalogRecovered, refreshCatalog, retryCatalog };
}

/** This browser's saved inspections, with their own error so it can be retried on its own. */
function useSavedList() {
  const [saved, setSaved] = useState<SavedInspection[]>([]);
  const [savedError, setSavedError] = useState("");
  const begin = useLatest();

  const refreshSaved = useCallback((signal?: AbortSignal) => {
    const current = begin();
    return listSaved(signal).then((items) => {
      if (!current()) return;
      setSaved(items);
      setSavedError("");
    }, (problem: unknown) => {
      if (current() && !signal?.aborted) setSavedError(errorText(problem));
    });
  }, [begin]);

  return { saved, savedError, refreshSaved };
}

/** Owns the open inspection, and brings in the saved list and the catalog. */
export function useInspection() {
  const catalogState = useCatalog();
  const savedState = useSavedList();
  const { refreshCatalog } = catalogState;
  const { refreshSaved } = savedState;
  const [report, setReport] = useState<Report | null>(null);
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

  useEffect(() => {
    const initialReads = new AbortController();
    refreshCatalog(initialReads.signal).catch(() => undefined);
    void refreshSaved(initialReads.signal);
    const id = queryId();
    if (id) {
      // Switching reports may cancel this read while the catalog and saved list are still loading.
      const controller = new AbortController();
      operation.current = controller;
      void fetchReport(id, controller);
    }
    return () => {
      initialReads.abort();
      operation.current?.abort();
    };
  }, [fetchReport, refreshCatalog, refreshSaved]);

  return { ...catalogState, ...savedState, report, setReport, state, setState, error, setError, busy, setBusy, load };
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
