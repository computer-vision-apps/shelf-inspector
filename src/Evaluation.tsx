import { percent, t } from "./content";
import type { ChallengeData, DetectorResult, EvaluationData, Label, RealResult } from "./types";

const CLASSES: Exclude<Label, "unknown">[] = ["gap", "occupied"];

function Rows({ id, result }: { id: string; result: DetectorResult }) {
  return <>{CLASSES.map((label) => {
    const metrics = result.classes[label];
    return <tr key={id + label}>
      <th scope="row">{t("detector." + id)}</th><td>{t("label." + label)}</td>
      <td>{percent(metrics.precision)}</td><td>{percent(metrics.recall)}</td>
      <td>{label === "gap" ? metrics.fp : "–"}</td><td>{label === "gap" ? metrics.fn : "–"}</td>
      <td>{t("evaluation.value", { ms: result.wall_latency.p95_ms })}</td>
    </tr>;
  })}</>;
}

function Failures({ detectors }: { detectors: [string, DetectorResult][] }) {
  return <details><summary>{t("evaluation.failures")}</summary>
    {detectors.map(([id, result]) => <div key={id}>
      <h3>{t("detector." + id)}</h3>
      <ul>{result.rows.filter((row) => row.truth !== row.prediction).map((row) =>
        <li key={row.scene + row.facing}>{t("evaluation.failureRow", { scene: row.scene, facing: row.facing,
          expected: t("label." + row.truth), predicted: t("label." + row.prediction) })}</li>)}</ul>
    </div>)}
  </details>;
}

function Challenge({ challenge }: { challenge: ChallengeData }) {
  return <details><summary>{t("evaluation.challenge")}</summary>
    <p>{t("evaluation.challengeDescription", { rows: challenge.row_count, facings: challenge.facing_count })}</p>
    <ul>{Object.entries(challenge.detectors).map(([id, result]) =>
      <li key={id}>{t("evaluation.challengeResult", { detector: t("detector." + id),
        falseAlarms: result.classes.gap.fp, missed: result.classes.gap.fn })}</li>)}</ul>
  </details>;
}

function Real({ result }: { result: RealResult }) {
  const point = result.operating_point;
  const rows: [string, string][] = [
    ["evaluation.ap", percent(result.ap50)],
    ["evaluation.precision", percent(point.precision)],
    ["evaluation.recall", percent(point.recall)],
    ["evaluation.fpPerImage", point.false_positives_per_image.toFixed(1)],
    ["evaluation.median", t("evaluation.seconds", { seconds: result.latency_seconds.p50 })],
  ];
  return <>
    <h3>{t("evaluation.realTitle")}</h3>
    <p className="muted">{t("evaluation.realDescription", { images: result.images, boxes: result.boxes })}</p>
    <table>
      <thead><tr><th scope="col">{t("evaluation.metric")}</th><th scope="col">{t("evaluation.result")}</th></tr></thead>
      <tbody>{rows.map(([key, value]) => <tr key={key}><th scope="row">{t(key)}</th><td>{value}</td></tr>)}</tbody>
    </table>
  </>;
}

export function Evaluation({ data, challenge, real }: { data: EvaluationData; challenge?: ChallengeData;
  real?: RealResult | null }) {
  const detectors = Object.entries(data.detectors);
  return <section className="card" aria-labelledby="evaluation-heading">
    <h2 id="evaluation-heading">{t("evaluation.title")}</h2>
    {real && <Real result={real}/>}
    <h3>{t("evaluation.syntheticTitle")}</h3>
    <p className="muted">{t("evaluation.description", { scenes: data.held_out_scenes, facings: data.held_out_facings })}</p>
    <p className="muted small-screen-hint">{t("evaluation.scroll")}</p>
    <div className="table-scroll" tabIndex={0} role="region" aria-labelledby="evaluation-heading">
      <table aria-labelledby="evaluation-heading">
        <thead><tr>{["model", "class", "precision", "recall", "falseAlarms", "misses", "p95"].map((key) =>
          <th scope="col" key={key}>{t("evaluation." + key)}</th>)}</tr></thead>
        <tbody>{detectors.map(([id, result]) => <Rows key={id} id={id} result={result}/>)}</tbody>
      </table>
    </div>
    <Failures detectors={detectors}/>
    {challenge && <Challenge challenge={challenge}/>}
    <p className="muted">{t("evaluation.foot")}</p>
  </section>;
}
