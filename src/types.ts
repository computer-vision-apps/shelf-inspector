export type Label = "gap" | "occupied" | "unknown";
export type Action = "accept" | "reject" | "correct";
export type Reason = "confirmed" | "glare" | "occlusion" | "shadow" | "packaging" | "geometry" | "other";
export type Category = "pantry" | "drinks" | "other";
export type Role = "before" | "after";
export type View = "source" | "rectified";
export type Point = [number, number];
export type InspectionStatus = "pending" | "ready" | "failed";

export interface ReviewEvent {
  version: number;
  created: number;
  action: Action;
  label: Label;
  reason: Reason;
  elapsed_ms: number | null;
  observed_category: Category | null;
}

export interface Finding {
  id: string;
  facing_id: string;
  category: Category;
  score: number;
  prediction: Label;
  uncertain: boolean;
  reason: string;
  source_polygon: Point[];
  rectified_polygon: Point[];
  version: number;
  review: ReviewEvent | null;
  history: ReviewEvent[];
  category_mismatch: boolean;
}

export interface Summary {
  facings: number;
  reviewed: number;
  potential_gaps: number;
  unresolved: number;
  category_mismatches: number;
}

export interface Frame {
  role: Role;
  width: number;
  height: number;
  captured_at: string | null;
  rectified_size: [number, number];
  exposure: { bright_fraction: number; dark_fraction: number };
  findings: Finding[];
  summary: Summary;
}

export interface Change {
  facing_id: string;
  before: Label;
  after: Label;
}

export interface Report {
  id: string;
  status: InspectionStatus;
  created: number;
  error: string | null;
  preview_available: boolean;
  detector: string;
  sample: string | null;
  frames: Frame[];
  comparison: Change[];
}

export interface SavedInspection {
  id: string;
  created: number;
  status: InspectionStatus;
}

export interface ClassMetrics {
  precision: number;
  recall: number;
  fp: number;
  fn: number;
}

export interface DetectorResult {
  classes: { gap: ClassMetrics; occupied: ClassMetrics };
  wall_latency: { p95_ms: number };
  rows: { scene: string; facing: string; truth: Label; prediction: Label }[];
}

export interface EvaluationData {
  held_out_scenes: number;
  held_out_facings: number;
  detectors: Record<string, DetectorResult>;
}

export interface ChallengeData {
  row_count: number;
  facing_count: number;
  detectors: Record<string, { classes: { gap: ClassMetrics } }>;
}

export interface Catalog {
  evaluation: EvaluationData;
  challenge: ChallengeData;
}

export interface ReviewPayload {
  version: number;
  action: Action;
  reason: Reason;
  label: Label | null;
  observed_category: Category | null;
  elapsed_ms: number;
}

export interface UploadPayload {
  image: string;
  corners: Point[];
  captured_at: string | null;
}

export interface StartPayload {
  detector: string;
  planogram: string;
  sample?: string;
  before?: UploadPayload;
  after?: UploadPayload | null;
  authorized?: boolean;
}
