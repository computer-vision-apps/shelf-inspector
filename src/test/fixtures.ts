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
  planograms: [{ id: "household-bay-demo", title: "Household bay · demo layout", note: "Invented for the demo." }],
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
  real: { images: 120, boxes: 17567, ap50: 0.5, latency_seconds: { p50: 4.2, p95: 5.1 },
    operating_point: { threshold: 0.2, precision: 0.7, recall: 0.6, false_positives_per_image: 12.5 } },
  models_available: false,
  mode: "local",
  retention_minutes: 43200,
  preview_retention_minutes: 1440,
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

/** A two-photo report from the product detector: gaps by row, detected products and no fixed facings. */
export function shelfReport(): Report {
  const base = report();
  const frame = base.frames[0];
  if (!frame) throw new Error("fixture");
  const gap = finding({ id: "before-G1", facing_id: "G1", kind: "gap", row: 1, category: null,
    reason: "wide-space", evidence: [], score: 0.8 });
  const bare = finding({ id: "before-G2", facing_id: "G2", kind: "gap", row: -1, category: null,
    reason: "empty-detected", evidence: ["empty-detected"], score: 0.4 });
  const products = [{ source_polygon: [[1, 1], [9, 1], [9, 9], [1, 9]] as [number, number][],
    rectified_box: [1, 1, 9, 9] as [number, number, number, number], score: 0.6 }];
  const before = { ...frame, findings: [gap, bare], products, rows: 2, inference_ms: 4200,
    summary: { ...frame.summary, potential_gaps: 2 } };
  const after = { ...before, role: "after" as const, findings: [{ ...gap, id: "after-G1" }], products: [],
    summary: { ...frame.summary, potential_gaps: 1 } };
  return report({ detector: "owlv2-zero-shot", sample: null, frames: [before, after], comparison: [] });
}
