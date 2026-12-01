import { type FormEvent, useEffect, useRef, useState } from "react";
import { t } from "./content";
import type { Action, Category, Finding, Label, Reason, ReviewEvent, ReviewPayload } from "./types";

const ACTIONS: Action[] = ["accept", "reject", "correct"];
const REASONS: Reason[] = ["confirmed", "glare", "occlusion", "shadow", "packaging", "geometry", "other"];
const LABELS: Label[] = ["gap", "occupied", "unknown"];
const CATEGORIES: (Category | "none")[] = ["none", "pantry", "drinks", "snacks", "household", "other"];

function History({ events }: { events: ReviewEvent[] }) {
  if (!events.length) return null;
  return <details>
    <summary>{t("review.history")}</summary>
    <ol>{events.map((event) => <li key={event.version}>{t("review.entry", {
      version: event.version, action: t("review." + event.action),
      label: t("label." + event.label), reason: t("reason." + event.reason),
    })}{event.observed_category && <small>{t("review.observed", {
      category: t("category." + event.observed_category),
    })}</small>}</li>)}</ol>
  </details>;
}

function CorrectedLabel({ prediction, label, onChange }: { prediction: Label; label: Label;
  onChange: (label: Label) => void }) {
  return <label>{t("review.label")}
    <select value={label} onChange={(event) => onChange(event.target.value as Label)}>
      {LABELS.filter((value) => value !== prediction).map((value) =>
        <option key={value} value={value}>{t("label." + value)}</option>)}
    </select>
  </label>;
}

/** The label a decision leaves on the finding: accept keeps the model label, reject marks it unresolved. */
export function resultLabel(action: Action, corrected: Label, prediction: Label): Label {
  if (action === "correct") return corrected;
  return action === "accept" ? prediction : "unknown";
}

function CategorySelect({ value, onChange }: { value: Category | "none"; onChange: (value: Category | "none") => void }) {
  return <label>{t("review.category")}
    <select value={value} onChange={(event) => onChange(event.target.value as Category | "none")}>
      {CATEGORIES.map((item) => <option key={item} value={item}>{t("category." + item)}</option>)}
    </select>
  </label>;
}

interface ReviewProps {
  finding: Finding;
  busy: boolean;
  onReview: (findingId: string, payload: ReviewPayload) => void;
}

export function Review({ finding, onReview, busy }: ReviewProps) {
  const [action, setAction] = useState<Action>("accept");
  const [label, setLabel] = useState<Label>(finding.prediction === "gap" ? "occupied" : "gap");
  const [reason, setReason] = useState<Reason>("confirmed");
  const [category, setCategory] = useState<Category | "none">(
    finding.review?.observed_category ?? finding.matched_category ?? "none");
  const result = resultLabel(action, label, finding.prediction);
  const opened = useRef(0);
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => { opened.current = performance.now(); }, []);
  useEffect(() => { heading.current?.focus(); }, [finding.version]);
  const atLimit = finding.version >= 32;

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    onReview(finding.id, { version: finding.version, action, reason,
      label: action === "correct" ? label : null,
      observed_category: result === "occupied" && category !== "none" ? category : null,
      elapsed_ms: Math.min(600_000, Math.round(performance.now() - opened.current)) });
  }

  return <section className="review-editor" aria-labelledby="review-title">
    <h3 id="review-title" ref={heading} tabIndex={-1}>{t("review.title", { id: finding.facing_id })}</h3>
    {atLimit && <p>{t("review.limit")}</p>}
    <form onSubmit={submit}>
      <fieldset className="editor-controls" disabled={busy || atLimit}>
        <legend className="sr-only">{t("review.title", { id: finding.facing_id })}</legend>
        <label>{t("review.action")}
          <select value={action} onChange={(event) => setAction(event.target.value as Action)}>
            {ACTIONS.map((value) => <option key={value} value={value}>{t("review." + value)}</option>)}
          </select>
        </label>
        {action === "correct" && <CorrectedLabel prediction={finding.prediction} label={label} onChange={setLabel}/>}
        <label>{t("review.reason")}
          <select value={reason} onChange={(event) => setReason(event.target.value as Reason)}>
            {REASONS.map((value) => <option key={value} value={value}>{t("reason." + value)}</option>)}
          </select>
        </label>
        {result === "occupied" && <CategorySelect value={category} onChange={setCategory}/>}
        <button className="primary" type="submit">{t(busy ? "review.saving" : "review.save")}</button>
      </fieldset>
    </form>
    <History events={finding.history}/>
  </section>;
}
