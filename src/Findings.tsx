import { useState } from "react";
import { inspections } from "./api";
import { locale, percent, t } from "./content";
import type { Change, Finding, Frame, Point, Role, View } from "./types";

const pointList = (points: Point[]) => points.map((point) => point.join(",")).join(" ");

interface ImageViewProps {
  reportId: string;
  frame: Frame;
  view: View;
  overlay: boolean;
  zoomed: boolean;
  active: string;
}

function Outline({ finding, width, view, active }: { finding: Finding; width: number; view: View; active: string }) {
  const points = view === "source" ? finding.source_polygon : finding.rectified_polygon;
  const gap = (finding.review?.label ?? finding.prediction) === "gap";
  const [x, y] = points[0] ?? [0, 0];
  return <g>
    <polygon points={pointList(points)} className={"outline " + (gap ? "gap " : "") + (active === finding.id ? "selected" : "")}/>
    <text x={x + width * .014} y={y + width * .019} fontSize={width * .018} className="facing-label">
      {finding.facing_id}
    </text>
  </g>;
}

function Caption({ frame }: { frame: Frame }) {
  const captured = frame.captured_at;
  return <figcaption><strong>{t("role." + frame.role)}</strong>
    {captured && <time dateTime={captured}>{new Intl.DateTimeFormat(locale, {
      dateStyle: "medium", timeStyle: "short" }).format(new Date(captured))}</time>}</figcaption>;
}

export function ImageView({ reportId, frame, view, overlay, zoomed, active }: ImageViewProps) {
  const [failed, setFailed] = useState(false);
  const [width, height] = view === "source" ? [frame.width, frame.height] : frame.rectified_size;
  const role = t("role." + frame.role);
  return <figure className="frame">
    <Caption frame={frame}/>
    {failed ? <p role="status">{t("state.previewError")}</p> :
      <div className={zoomed ? "viewer magnified" : "viewer"} tabIndex={zoomed ? 0 : undefined}
        role={zoomed ? "region" : undefined} aria-label={zoomed ? t("workspace.pan") : undefined}>
        <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={t("workspace.frame", { role })}>
          <image href={`${inspections}/${reportId}/preview/${frame.role}/${view}`}
            width={width} height={height} preserveAspectRatio="none" onError={() => setFailed(true)}/>
          {overlay && frame.findings.map((finding) =>
            <Outline key={finding.id} finding={finding} width={width} view={view} active={active}/>)}
        </svg>
      </div>}
    <p className="exposure">{t("workspace.exposure", { bright: percent(frame.exposure.bright_fraction),
      dark: percent(frame.exposure.dark_fraction) })}</p>
  </figure>;
}

function FindingRow({ finding, selected, onSelect }: { finding: Finding; selected: string;
  onSelect: (id: string) => void }) {
  return <tr role="row" className={selected === finding.id ? "active-row" : ""}>
    <th scope="row" role="rowheader">{finding.facing_id}<small>{t("category." + finding.category)}</small></th>
    <td role="cell" className="prediction-cell">
      <span className={finding.prediction === "gap" ? "gap-label" : ""}>{t("label." + finding.prediction)}</span>
      <small>{finding.uncertain && <strong>{t("findings.uncertain")} · </strong>}{t("reason." + finding.reason)}</small>
    </td>
    <td role="cell"><span className="mobile-label" aria-hidden="true">{t("findings.score")}</span>{percent(finding.score)}</td>
    <td role="cell">
      <span className="mobile-label" aria-hidden="true">{t("findings.review")}</span>
      {finding.review ? t("label." + finding.review.label) : t("findings.unreviewed")}
      {finding.review?.observed_category && <small>{t("review.observed", {
        category: t("category." + finding.review.observed_category),
      })}</small>}
      {finding.category_mismatch && <small className="gap-label">{t("findings.categoryMismatch")}</small>}
    </td>
    <td role="cell" className="review-cell"><button type="button" onClick={() => onSelect(finding.id)}>
      {t("findings.select", { id: finding.facing_id })}</button></td>
  </tr>;
}

export function FindingTable({ findings, selected, onSelect }: { findings: Finding[]; selected: string;
  onSelect: (id: string) => void }) {
  return <div className="table-scroll" tabIndex={0} role="region" aria-labelledby="findings-heading">
    <table className="findings-table" role="table">
      <caption>{t("findings.caption")}</caption>
      <thead role="rowgroup"><tr role="row">{["facing", "prediction", "score", "review", "action"].map((key) =>
        <th scope="col" role="columnheader" key={key}>{t("findings." + key)}</th>)}</tr></thead>
      <tbody role="rowgroup">{findings.map((finding) =>
        <FindingRow key={finding.id} finding={finding} selected={selected} onSelect={onSelect}/>)}</tbody>
    </table>
  </div>;
}

export function Comparison({ changes }: { changes: Change[] }) {
  if (!changes.length) return null;
  const roles: Role[] = ["before", "after"];
  return <section className="card">
    <h2>{t("findings.compare")}</h2>
    <table>
      <caption>{t("findings.compareCaption")}</caption>
      <thead><tr><th scope="col">{t("findings.facing")}</th>
        {roles.map((role) => <th key={role} scope="col">{t("role." + role)}</th>)}</tr></thead>
      <tbody>{changes.map((item) => <tr key={item.facing_id}>
        <th scope="row">{item.facing_id}</th>
        {roles.map((role) => <td key={role}>{t("label." + item[role])}</td>)}
      </tr>)}</tbody>
    </table>
  </section>;
}

