import React from "react";
import { percent, t } from "./content";

export function Evaluation({ data, challenge }) {
  if (!data) return null;
  const detectors = Object.entries(data.detectors);
  return <section className="card" aria-labelledby="evaluation-heading">
    <h2 id="evaluation-heading">{t("evaluation.title")}</h2>
    <p className="muted">{t("evaluation.description", {scenes: data.held_out_scenes, facings: data.held_out_facings})}</p>
    <p className="muted small-screen-hint">{t("evaluation.scroll")}</p>
    <div className="table-scroll" tabIndex="0" role="region" aria-labelledby="evaluation-heading"><table aria-labelledby="evaluation-heading">
      <thead><tr>{["model", "class", "precision", "recall", "falseAlarms", "misses", "p95"].map((key) =>
        <th scope="col" key={key}>{t("evaluation." + key)}</th>)}</tr></thead>
      <tbody>{detectors.flatMap(([id, result]) => ["gap", "occupied"].map((label) => {
        const metrics = result.classes[label];
        return <tr key={id + label}>
          <th scope="row">{t("detector." + id)}</th><td>{t("label." + label)}</td>
          <td>{percent(metrics.precision)}</td><td>{percent(metrics.recall)}</td>
          <td>{label === "gap" ? metrics.fp : "–"}</td><td>{label === "gap" ? metrics.fn : "–"}</td>
          <td>{t("evaluation.value", {ms: result.wall_latency.p95_ms})}</td>
        </tr>;
      }))}</tbody>
    </table></div>
    <details><summary>{t("evaluation.failures")}</summary>
      {detectors.map(([id, result]) => <div key={id}>
        <h3>{t("detector." + id)}</h3>
        <ul>{result.rows.filter((row) => row.truth !== row.prediction).map((row) =>
          <li key={row.scene + row.facing}>{t("evaluation.failureRow", {scene: row.scene, facing: row.facing,
            expected: t("label." + row.truth), predicted: t("label." + row.prediction)})}</li>)}</ul>
      </div>)}
    </details>
    {challenge && <details><summary>{t("evaluation.challenge")}</summary>
      <p>{t("evaluation.challengeDescription", {rows: challenge.row_count, facings: challenge.facing_count})}</p>
      <ul>{Object.entries(challenge.detectors).map(([id, result]) =>
        <li key={id}>{t("evaluation.challengeResult", {detector: t("detector." + id),
          falseAlarms: result.classes.gap.fp, missed: result.classes.gap.fn})}</li>)}</ul>
    </details>}
    <p className="muted">{t("evaluation.foot")}</p>
  </section>;
}
