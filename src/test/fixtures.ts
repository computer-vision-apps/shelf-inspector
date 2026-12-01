import { vi } from "vitest";
import type { Catalog, Finding, Report } from "../types";

export function finding(overrides: Partial<Finding> = {}): Finding {
  return {
    id: "before-A1", facing_id: "A1", category: "pantry", score: 0.81, prediction: "gap", uncertain: true,
    reason: "glare", source_polygon: [[10, 10], [60, 10], [60, 80], [10, 80]],
    rectified_polygon: [[44, 51], [233, 51], [233, 300], [44, 300]], version: 0, review: null, history: [],
    category_mismatch: false, ...overrides,
  };
}

export function report(overrides: Partial<Report> = {}): Report {
  return {
    id: "a".repeat(32), status: "ready", created: 1_790_000_000, error: null, preview_available: true,
    detector: "brightness-v1", sample: "glare", comparison: [],
    frames: [{
      role: "before", width: 860, height: 490, captured_at: null, rectified_size: [720, 360],
      exposure: { bright_fraction: 0.05, dark_fraction: 0.1 },
      findings: [finding(), finding({ id: "before-A2", facing_id: "A2", prediction: "occupied", score: 0.2,
        uncertain: false, reason: "visual-only" })],
      summary: { facings: 2, reviewed: 0, potential_gaps: 1, unresolved: 0, category_mismatches: 0 },
    }],
    ...overrides,
  };
}

export const catalog: Catalog = {
  evaluation: {
    held_out_scenes: 9, held_out_facings: 27,
    detectors: {
      "brightness-v1": {
        classes: { gap: { precision: 0.786, recall: 0.846, fp: 3, fn: 2 },
          occupied: { precision: 0.846, recall: 0.786, fp: 2, fn: 3 } },
        wall_latency: { p95_ms: 5.4 },
        rows: [{ scene: "test-glare", facing: "A1", truth: "occupied", prediction: "gap" }],
      },
    },
  },
  challenge: { row_count: 2, facing_count: 6,
    detectors: { "brightness-v1": { classes: { gap: { precision: 1, recall: 1, fp: 0, fn: 0 } } } } },
};

export function json(body: unknown, status = 200): Response {
  return new Response(status === 204 ? null : JSON.stringify(body), {
    status, headers: { "Content-Type": "application/json" },
  });
}

type Route = (url: string, init?: RequestInit) => Response | undefined;

/** Stubs fetch with a list of handlers; the first one that returns a response wins. */
export function stubFetch(...routes: Route[]) {
  const mock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    for (const route of routes) {
      const response = route(url, init);
      if (response) return Promise.resolve(response);
    }
    return Promise.resolve(json({ code: "not-found" }, 404));
  });
  vi.stubGlobal("fetch", mock);
  return mock;
}
