import { act, render, renderHook, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";
import { catalog, json, report, stubFetch } from "./test/fixtures";
import { useInspection } from "./useInspection";

const API = "/api/v1/shelf-inspections";
const READY = report();
const SAVED = [{ id: READY.id, created: READY.created, status: "ready" }];
const demo = { ...catalog, mode: "demo", retention_minutes: 30, preview_retention_minutes: 30 };

/** A backend whose catalog and saved list can each be told to fail a number of times. */
function backend({ catalogFailures = 0, listFailures = 0, body = demo }:
  { catalogFailures?: number; listFailures?: number; body?: unknown } = {}) {
  const remaining = { catalog: catalogFailures, list: listFailures };
  return stubFetch(
    (url) => url !== "/api/v1/catalog" ? undefined
      : remaining.catalog-- > 0 ? json({}, 503) : json(body),
    (url) => url === "/api/v1/session" ? json(null, 204) : undefined,
    (url) => url !== API ? undefined : remaining.list-- > 0 ? json({}, 503) : json(SAVED),
    (url) => url === `${API}/${READY.id}` ? json(READY) : undefined,
  );
}

const retryCatalog = () => screen.findByRole("button", { name: "Retry loading shelf options" });
const posts = (mock: ReturnType<typeof backend>) => mock.mock.calls.filter(([, init]) => init?.method === "POST");

describe("catalog recovery", () => {
  beforeEach(() => history.replaceState(null, "", "/"));

  it("offers a keyboard retry and then shows the mode and retention the server reports", async () => {
    backend({ catalogFailures: 1 });
    render(<App/>);
    const retry = await retryCatalog();
    expect(screen.getByRole("alert")).toHaveTextContent(/shelf options could not be loaded/i);
    expect(screen.queryByLabelText("Image source")).not.toBeInTheDocument();
    expect(screen.queryByRole("note")).not.toBeInTheDocument();
    expect(screen.getByRole("contentinfo")).not.toHaveTextContent(/30 minutes|24 hours|30 days/);
    expect(screen.queryByText(/then select Run inspection/)).not.toBeInTheDocument();

    retry.focus();
    await userEvent.keyboard("{Enter}");
    const source = await screen.findByLabelText("Image source");
    await waitFor(() => expect(source).toHaveFocus());
    expect(screen.getByRole("note")).toHaveTextContent(/public demo/i);
    expect(screen.getByRole("contentinfo")).toHaveTextContent(/previews.*30 minutes.*records.*30 minutes/i);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("keeps the retry focused and available when it fails again", async () => {
    const mock = backend({ catalogFailures: 2 });
    render(<App/>);
    await userEvent.click(await retryCatalog());
    await screen.findByRole("alert");
    expect(await retryCatalog()).toHaveFocus();
    await userEvent.click(await retryCatalog());
    expect(await screen.findByLabelText("Image source")).toBeInTheDocument();
    expect(mock.mock.calls.filter(([url]) => url === "/api/v1/catalog")).toHaveLength(3);
  });

  it("leaves an open inspection and the saved list usable, and submits nothing", async () => {
    history.replaceState(null, "", `/?inspection=${READY.id}`);
    const mock = backend({ catalogFailures: 1 });
    render(<App/>);
    expect(await screen.findByRole("heading", { name: "Shelf inspection" })).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent(/shelf options/i);
    expect(screen.getByText("Saved inspections")).toBeInTheDocument();
    await userEvent.click(await retryCatalog());
    expect(await screen.findByLabelText("Image source")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Shelf inspection" })).toBeInTheDocument();
    expect(posts(mock)).toHaveLength(0);
  });

  it("treats a malformed catalog as a failed load instead of rendering it", async () => {
    backend({ body: { models_available: true } });
    render(<App/>);
    expect(await retryCatalog()).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1 })).toBeInTheDocument();
    expect(screen.queryByLabelText("Image source")).not.toBeInTheDocument();
  });

  it("offers its own retry when the saved list cannot be loaded", async () => {
    backend({ listFailures: 1 });
    render(<App/>);
    const retry = await screen.findByRole("button", { name: "Retry loading saved inspections" });
    expect(screen.getByRole("alert")).toHaveTextContent(/saved inspections could not be loaded/i);
    expect(await screen.findByLabelText("Image source")).toBeInTheDocument();
    await userEvent.click(retry);
    const summary = await screen.findByText("Saved inspections");
    expect(within(summary.closest("details") ?? document.body).getAllByRole("listitem", { hidden: true }))
      .toHaveLength(1);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});

/** Holds each request until the test answers it, so answers can arrive out of order. */
function heldFetch() {
  const held: { url: string; answer: (body: unknown, status?: number) => Promise<void> }[] = [];
  vi.stubGlobal("fetch", vi.fn((url: string) => url === "/api/v1/session"
    ? Promise.resolve(json(null, 204))
    : new Promise<Response>((resolve) => held.push({ url, answer: async (body, status = 200) => {
      await act(async () => { resolve(json(body, status)); await new Promise((done) => setTimeout(done, 0)); });
    } }))));
  return (url: string) => held.filter((request) => request.url === url);
}

describe("stale responses", () => {
  beforeEach(() => history.replaceState(null, "", "/"));

  it("ignores an older catalog answer, whether it succeeds or fails late", async () => {
    const requests = heldFetch();
    const { result } = renderHook(() => useInspection());
    await waitFor(() => expect(requests("/api/v1/catalog")).toHaveLength(1));
    let newer: Promise<void> | undefined;
    act(() => { newer = result.current.refreshCatalog(); });
    await requests("/api/v1/catalog")[1]?.answer(demo);
    await act(async () => { await newer; });
    await requests("/api/v1/catalog")[0]?.answer(catalog);
    expect(result.current.catalog?.mode).toBe("demo");

    act(() => { void result.current.refreshCatalog().catch(() => undefined); });
    act(() => { newer = result.current.refreshCatalog(); });
    await requests("/api/v1/catalog")[3]?.answer(demo);
    await requests("/api/v1/catalog")[2]?.answer({}, 503);
    expect(result.current.catalogError).toBe("");
  });

  it("ignores an older saved list that arrives after a newer one", async () => {
    const requests = heldFetch();
    const { result } = renderHook(() => useInspection());
    await waitFor(() => expect(requests(API)).toHaveLength(1));
    act(() => { void result.current.refreshSaved(); });
    await waitFor(() => expect(requests(API)).toHaveLength(2));
    await requests(API)[1]?.answer(SAVED);
    await requests(API)[0]?.answer([]);
    expect(result.current.saved).toHaveLength(1);
  });
});
