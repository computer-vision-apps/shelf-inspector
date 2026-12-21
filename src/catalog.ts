import type { Catalog } from "./types";

type Body = Record<string, unknown>;

const record = (value: unknown): value is Body => typeof value === "object" && value !== null;
const positive = (value: unknown) => typeof value === "number" && value > 0;

/** Mode, retention and model availability: what the page tells people about their photos. */
const hasService = (body: Body) => (body.mode === "local" || body.mode === "demo")
  && positive(body.retention_minutes) && positive(body.preview_retention_minutes)
  && typeof body.models_available === "boolean";

const hasDetectors = (value: unknown) => record(value) && record(value.detectors);

const hasContent = (body: Body) => Array.isArray(body.planograms) && hasDetectors(body.evaluation)
  && hasDetectors(body.challenge) && (body.real === null || record(body.real));

/** An answer the page cannot show truthfully is treated as a failed load, which can be retried. */
export const isCatalog = (value: unknown): value is Catalog =>
  record(value) && hasService(value) && hasContent(value);
