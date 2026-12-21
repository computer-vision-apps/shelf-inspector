import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import { App } from "./App";
import { catalog, json, report, stubFetch } from "./test/fixtures";

const API = "/api/v1/shelf-inspections";
const READY = report();

function backend(state: { deleted?: boolean; conflict?: boolean } = {}) {
  return stubFetch(
    (url) => url === "/api/v1/catalog" ? json(catalog) : undefined,
    (url) => url === "/api/v1/session" ? json(null, 204) : undefined,
    (url, init) => url === API && init?.method === "GET"
      ? json(state.deleted ? [] : [{ id: READY.id, created: READY.created, status: "ready" }]) : undefined,
    (url, init) => url === API && init?.method === "POST" ? json({ id: READY.id, status: "pending" }, 202) : undefined,
    (url, init) => url.endsWith("/findings/before-A1") && init?.method === "PATCH"
      ? (state.conflict ? json({ code: "review-conflict" }, 409) : json(READY)) : undefined,
    (url, init) => url === `${API}/${READY.id}` && init?.method === "DELETE" ? json(null, 204) : undefined,
    (url) => url === `${API}/${READY.id}` ? json(READY) : undefined,
  );
}

describe("App", () => {
  beforeEach(() => history.replaceState(null, "", "/"));

  it("runs a sample inspection and shows findings, comparison controls and the evaluation", async () => {
    backend();
    render(<App/>);
    expect(await screen.findByRole("heading", { name: "How well it works" })).toBeInTheDocument();
    expect(screen.getByRole("contentinfo")).toHaveTextContent(/previews.*24 hours.*records.*30 days/i);
    await userEvent.click(screen.getByRole("button", { name: "Run inspection" }));
    expect(await screen.findByRole("heading", { name: "Shelf inspection" })).toBeInTheDocument();
    expect(location.search).toContain(READY.id);
    const table = screen.getByRole("table", { name: /Each row is something the app thinks needs a look/ });
    expect(within(table).getAllByRole("row")).toHaveLength(3);
    await userEvent.click(screen.getByRole("button", { name: "Review A1" }));
    expect(screen.getByRole("heading", { name: "Review A1" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Save review" }));
    expect(await screen.findByText("Review saved.")).toBeInTheDocument();
  });

  it("reloads after a conflicting review and reports it", async () => {
    history.replaceState(null, "", `/?inspection=${READY.id}`);
    backend({ conflict: true });
    render(<App/>);
    await userEvent.click(await screen.findByRole("button", { name: "Review A1" }));
    await userEvent.click(screen.getByRole("button", { name: "Save review" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/newer review/);
  });

  it("deletes the open inspection after confirmation", async () => {
    history.replaceState(null, "", `/?inspection=${READY.id}`);
    const state = { deleted: false };
    backend(state);
    render(<App/>);
    await userEvent.click(await screen.findByRole("button", { name: "Delete inspection" }));
    state.deleted = true;
    await userEvent.click(screen.getByRole("button", { name: "Confirm deletion" }));
    expect(await screen.findByText("Inspection deleted.")).toBeInTheDocument();
    expect(location.search).toBe("");
  });

  it("shows the public-demo banner in demo mode", async () => {
    stubFetch(
      (url) => url === "/api/v1/catalog" ? json({ ...catalog, mode: "demo", retention_minutes: 30,
        preview_retention_minutes: 30 }) : undefined,
      (url) => url === "/api/v1/session" ? json(null, 204) : undefined,
      (url) => url === API ? json([]) : undefined,
    );
    render(<App/>);
    expect(await screen.findByRole("note")).toHaveTextContent(/public demo/i);
    const footer = screen.getByRole("contentinfo");
    expect(footer).toHaveTextContent(/previews.*30 minutes.*records.*30 minutes/i);
    expect(footer).not.toHaveTextContent(/24 hours|30 days/);
  });

  it("offers a retry when an inspection cannot be loaded", async () => {
    history.replaceState(null, "", "/?inspection=missing");
    backend();
    render(<App/>);
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Retry loading inspection" })).toBeInTheDocument();
  });
});
