import React, { useEffect, useRef, useState } from "react";
import { t } from "./content";

export function Review({ finding, onReview, busy }) {
  const [action, setAction] = useState("accept");
  const [label, setLabel] = useState(finding.prediction === "gap" ? "occupied" : "gap");
  const [reason, setReason] = useState("confirmed");
  const [category, setCategory] = useState(finding.review?.observed_category ?? "none");
  const result = action === "correct" ? label : action === "accept" ? finding.prediction : "unknown";
  const opened = useRef(performance.now());
  const heading = useRef(null);
  useEffect(() => { heading.current?.focus(); }, [finding.version]);
  const atLimit = finding.version >= 32;

  function submit(event) {
    event.preventDefault();
    onReview(finding.id, { version: finding.version, action, reason,
      label: action === "correct" ? label : null,
      observed_category: result === "occupied" && category !== "none" ? category : null,
      elapsed_ms: Math.min(600_000, Math.round(performance.now() - opened.current)) });
  }

  return <section className="review-editor" aria-labelledby="review-title">
    <h3 id="review-title" ref={heading} tabIndex="-1">{t("review.title", {id: finding.facing_id})}</h3>
    {atLimit && <p>{t("review.limit")}</p>}
    <form onSubmit={submit}>
      <fieldset className="editor-controls" disabled={busy || atLimit}>
        <legend className="sr-only">{t("review.title", {id: finding.facing_id})}</legend>
        <label>{t("review.action")}
          <select value={action} onChange={(event) => setAction(event.target.value)}>
            {["accept", "reject", "correct"].map((value) =>
              <option key={value} value={value}>{t("review." + value)}</option>)}
          </select>
        </label>
        {action === "correct" && <label>{t("review.label")}
          <select value={label} onChange={(event) => setLabel(event.target.value)}>
            {["gap", "occupied", "unknown"].filter((value) => value !== finding.prediction).map((value) =>
              <option key={value} value={value}>{t("label." + value)}</option>)}
          </select>
        </label>}
        <label>{t("review.reason")}
          <select value={reason} onChange={(event) => setReason(event.target.value)}>
            {["confirmed", "glare", "occlusion", "shadow", "packaging", "geometry", "other"].map((value) =>
              <option key={value} value={value}>{t("reason." + value)}</option>)}
          </select>
        </label>
        {result === "occupied" && <label>{t("review.category")}
          <select value={category} onChange={(event) => setCategory(event.target.value)}>
            {["none", "pantry", "drinks", "other"].map((value) =>
              <option key={value} value={value}>{t("category." + value)}</option>)}
          </select>
        </label>}
        <button className="primary" type="submit">{t(busy ? "review.saving" : "review.save")}</button>
      </fieldset>
    </form>
    {finding.history.length > 0 && <details>
      <summary>{t("review.history")}</summary>
      <ol>{finding.history.map((event) => <li key={event.version}>{t("review.entry", {
        version: event.version, action: t("review." + event.action),
        label: t("label." + event.label), reason: t("reason." + event.reason)
      })}{event.observed_category && <small>{t("review.observed", {
        category: t("category." + event.observed_category)
      })}</small>}</li>)}</ol>
    </details>}
  </section>;
}
