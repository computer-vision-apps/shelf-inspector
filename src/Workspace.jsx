import React, { useState } from "react";
import { inspections } from "./api";
import { locale, percent, t } from "./content";
import { Review } from "./Review";

const pointList = (points) => points.map((point) => point.join(",")).join(" ");

function ImageView({ report, frame, view, overlay, zoomed, active }) {
  const [failed, setFailed] = useState(false);
  const [width, height] = view === "source" ? [frame.width, frame.height] : frame.rectified_size;
  const role = t("role." + frame.role);
  const timestamp = frame.captured_at && new Intl.DateTimeFormat(locale, {
    dateStyle: "medium", timeStyle: "short"
  }).format(new Date(frame.captured_at));
  const polygons = view === "source" ? "source_polygon" : "rectified_polygon";
  return <figure className="frame">
    <figcaption><strong>{role}</strong>{timestamp && <time dateTime={frame.captured_at}>{timestamp}</time>}</figcaption>
    {failed ? <p role="status">{t("state.previewError")}</p> :
      <div className={zoomed ? "viewer magnified" : "viewer"} tabIndex={zoomed ? 0 : undefined}
        aria-label={zoomed ? t("workspace.pan") : undefined}>
        <svg viewBox={"0 0 " + width + " " + height} role="img" aria-label={t("workspace.frame", {role})}>
          <image href={inspections + "/" + report.id + "/preview/" + frame.role + "/" + view}
            width={width} height={height} preserveAspectRatio="none" onError={() => setFailed(true)}/>
          {overlay && frame.findings.map((finding) => {
            const points = finding[polygons];
            const gap = (finding.review?.label ?? finding.prediction) === "gap";
            const position = {x: points[0][0] + width * .014, y: points[0][1] + width * .019};
            return <g key={finding.id}>
              <polygon points={pointList(points)} className={"outline " + (gap ? "gap " : "")
                + (active === finding.id ? "selected" : "")}/>
              <text {...position} fontSize={width * .018} className="facing-label">{finding.facing_id}</text>
            </g>;
          })}
        </svg>
      </div>}
    <p className="exposure">{t("workspace.exposure", {bright: percent(frame.exposure.bright_fraction),
      dark: percent(frame.exposure.dark_fraction)})}</p>
  </figure>;
}

function FindingTable({ findings, selected, onSelect }) {
  return <div className="table-scroll" tabIndex="0" role="region" aria-labelledby="findings-heading">
    <table className="findings-table" role="table">
      <caption>{t("findings.caption")}</caption>
      <thead role="rowgroup"><tr role="row">{["facing", "prediction", "score", "review", "action"].map((key) =>
        <th scope="col" role="columnheader" key={key}>{t("findings." + key)}</th>)}</tr></thead>
      <tbody role="rowgroup">{findings.map((finding) => <tr role="row" key={finding.id} className={selected === finding.id ? "active-row" : ""}>
        <th scope="row" role="rowheader">{finding.facing_id}<small>{t("category." + finding.category)}</small></th>
        <td role="cell" className="prediction-cell"><span className={finding.prediction === "gap" ? "gap-label" : ""}>{t("label." + finding.prediction)}</span>
          <small>{finding.uncertain && <strong>{t("findings.uncertain")} · </strong>}{t("reason." + finding.reason)}</small></td>
        <td role="cell"><span className="mobile-label" aria-hidden="true">{t("findings.score")}</span>{percent(finding.score)}</td>
        <td role="cell">
          <span className="mobile-label" aria-hidden="true">{t("findings.review")}</span>
          {finding.review ? t("label." + finding.review.label) : t("findings.unreviewed")}
          {finding.review?.observed_category && <small>{t("review.observed", {
            category: t("category." + finding.review.observed_category)
          })}</small>}
          {finding.category_mismatch && <small className="gap-label">{t("findings.categoryMismatch")}</small>}
        </td>
        <td role="cell" className="review-cell"><button type="button" onClick={() => onSelect(finding.id)}>
          {t("findings.select", {id: finding.facing_id})}</button></td>
      </tr>)}</tbody>
    </table>
  </div>;
}

function Comparison({ changes }) {
  if (!changes.length) return null;
  return <section className="card">
    <h2>{t("findings.compare")}</h2>
    <table>
      <caption>{t("findings.compareCaption")}</caption>
      <thead><tr><th scope="col">{t("findings.facing")}</th>
        {["before", "after"].map((role) => <th key={role} scope="col">{t("role." + role)}</th>)}</tr></thead>
      <tbody>{changes.map((change) => <tr key={change.facing_id}>
        <th scope="row">{change.facing_id}</th>
        {["before", "after"].map((role) => <td key={role}>{t("label." + change[role])}</td>)}
      </tr>)}</tbody>
    </table>
  </section>;
}

export function Workspace({ report, onReview, onDelete, busy }) {
  const [view, setView] = useState("source");
  const [overlay, setOverlay] = useState(true);
  const [zoom, setZoom] = useState("fit");
  const [role, setRole] = useState("before");
  const [category, setCategory] = useState("all");
  const [selected, setSelected] = useState("");
  const [confirm, setConfirm] = useState(false);
  const frame = report.frames.find((item) => item.role === role);
  const visible = frame.findings.filter((finding) => category === "all" || finding.category === category);
  const finding = visible.find((item) => item.id === selected);
  const total = report.frames.flatMap((item) => item.findings);
  return <>
    <section className="card" aria-labelledby="workspace-heading">
      <div className="section-head">
        <div><h2 id="workspace-heading">{t("workspace.title")}</h2>
          <p className="muted">{report.sample ? t("source." + (report.sample === "glare" ? "sample" : report.sample))
            : t("workspace.authorized")} · {t("detector." + report.detector)}</p></div>
        <div className="actions">
          <a className="button" href={inspections + "/" + report.id + "/export"} download>{t("workspace.export")}</a>
          {confirm ? <>
            <button type="button" className="danger" disabled={busy} onClick={onDelete}>{t("workspace.confirmDelete")}</button>
            <button type="button" onClick={() => setConfirm(false)}>{t("workspace.cancel")}</button>
          </> : <button type="button" onClick={() => setConfirm(true)}>{t("workspace.delete")}</button>}
        </div>
      </div>
      {report.preview_available ? <>
        <div className="toolbar">
          <label>{t("workspace.display")}<select value={view} onChange={(event) => setView(event.target.value)}>
            {["source", "rectified"].map((key) => <option key={key} value={key}>{t("workspace." + key)}</option>)}
          </select></label>
          <label>{t("workspace.zoom")}<select value={zoom} onChange={(event) => setZoom(event.target.value)}>
            {["fit", "zoomed"].map((key) => <option key={key} value={key}>{t("workspace." + key)}</option>)}
          </select></label>
          <label className="check"><input type="checkbox" checked={overlay}
            onChange={(event) => setOverlay(event.target.checked)}/>{t("workspace.overlay")}</label>
        </div>
        <div className={report.frames.length > 1 ? "split" : ""}>
          {report.frames.map((item) => <ImageView key={item.role + view} report={report} frame={item} view={view}
            overlay={overlay} zoomed={zoom === "zoomed"} active={selected}/>)}
        </div>
      </> : <p>{t("workspace.previewExpired")}</p>}
    </section>
    <section className="card" aria-labelledby="findings-heading">
      <div className="section-head">
        <div><h2 id="findings-heading">{t("findings.title")}</h2><p className="muted">{t("findings.status", {
          n: total.filter((item) => item.review).length, total: total.length
        })}</p>
          <p className="muted">{t("findings.summary", frame.summary)}</p>
        </div>
        <div className="actions">
          {report.frames.length > 1 && <label>{t("findings.frame")}
            <select value={role} onChange={(event) => { setRole(event.target.value); setSelected(""); }}>
              {report.frames.map((item) => <option key={item.role} value={item.role}>{t("role." + item.role)}</option>)}
            </select>
          </label>}
          <label>{t("findings.filter")}
            <select value={category} onChange={(event) => { setCategory(event.target.value); setSelected(""); }}>
              <option value="all">{t("findings.all")}</option>
              {["pantry", "drinks"].map((key) => <option key={key} value={key}>{t("category." + key)}</option>)}
            </select>
          </label>
        </div>
      </div>
      {visible.length ? <FindingTable findings={visible} selected={selected} onSelect={setSelected}/>
        : <p>{t("findings.filtered")}</p>}
      {finding && <Review key={finding.id} finding={finding} onReview={onReview} busy={busy}/>}
    </section>
    <Comparison changes={report.comparison}/>
  </>;
}
