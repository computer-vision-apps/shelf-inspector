import { useState } from "react";
import { inspections } from "./api";
import { t } from "./content";
import { Comparison, FindingTable, ImageView, Totals } from "./Findings";
import { Review } from "./Review";
import type { Category, Report, ReviewPayload, Role, View } from "./types";

export interface WorkspaceProps {
  report: Report;
  busy: boolean;
  onReview: (findingId: string, payload: ReviewPayload) => void;
  onDelete: () => void;
}

function Images({ report, selected }: { report: Report; selected: string }) {
  const [view, setView] = useState<View>("source");
  const [overlay, setOverlay] = useState(true);
  const [products, setProducts] = useState(true);
  const detected = report.frames.some((frame) => frame.products);
  const [zoom, setZoom] = useState<"fit" | "zoomed">("fit");
  if (!report.preview_available) return <p>{t("workspace.previewExpired")}</p>;
  return <>
    <div className="toolbar">
      <label>{t("workspace.display")}<select value={view} onChange={(event) => setView(event.target.value as View)}>
        {["source", "rectified"].map((key) => <option key={key} value={key}>{t("workspace." + key)}</option>)}
      </select></label>
      <label>{t("workspace.zoom")}
        <select value={zoom} onChange={(event) => setZoom(event.target.value as "fit" | "zoomed")}>
          {["fit", "zoomed"].map((key) => <option key={key} value={key}>{t("workspace." + key)}</option>)}
        </select></label>
      <label className="check"><input type="checkbox" checked={overlay}
        onChange={(event) => setOverlay(event.target.checked)}/>{t("workspace.overlay")}</label>
      {detected && <label className="check"><input type="checkbox" checked={products}
        onChange={(event) => setProducts(event.target.checked)}/>{t("workspace.products")}</label>}
    </div>
    <div className={report.frames.length > 1 ? "split" : ""}>
      {report.frames.map((item) => <ImageView key={item.role + view} reportId={report.id} frame={item} view={view}
        overlay={overlay} products={products} zoomed={zoom === "zoomed"} active={selected}/>)}
    </div>
  </>;
}

function DeleteControls({ busy, onDelete }: { busy: boolean; onDelete: () => void }) {
  const [confirm, setConfirm] = useState(false);
  return confirm ? <>
    <button type="button" className="danger" disabled={busy} onClick={onDelete}>{t("workspace.confirmDelete")}</button>
    <button type="button" onClick={() => setConfirm(false)}>{t("workspace.cancel")}</button>
  </> : <button type="button" onClick={() => setConfirm(true)}>{t("workspace.delete")}</button>;
}

interface FindingsProps extends Pick<WorkspaceProps, "report" | "busy" | "onReview"> {
  selected: string;
  onSelect: (id: string) => void;
}

function FindingsSection({ report, busy, onReview, selected, onSelect }: FindingsProps) {
  const [role, setRole] = useState<Role>("before");
  const [category, setCategory] = useState<Category | "all">("all");
  const frame = report.frames.find((item) => item.role === role) ?? report.frames[0];
  if (!frame) return null;
  const visible = frame.findings.filter((finding) => category === "all" || finding.category === category);
  const finding = visible.find((item) => item.id === selected);
  const total = report.frames.flatMap((item) => item.findings);
  return <section className="card" aria-labelledby="findings-heading">
    <div className="section-head">
      <div><h2 id="findings-heading">{t("findings.title")}</h2><p className="muted">{t("findings.status", {
        n: total.filter((item) => item.review).length, total: total.length,
      })}</p>
        <p className="muted">{t("findings.summary", { ...frame.summary })}</p>
        {frame.products && <p className="muted">{t("workspace.productCount", { products: frame.products.length,
          rows: frame.rows ?? 0, seconds: ((frame.inference_ms ?? 0) / 1000).toFixed(1) })}</p>}
      </div>
      <div className="actions">
        {report.frames.length > 1 && <label>{t("findings.frame")}
          <select value={role} onChange={(event) => { setRole(event.target.value as Role); onSelect(""); }}>
            {report.frames.map((item) => <option key={item.role} value={item.role}>{t("role." + item.role)}</option>)}
          </select>
        </label>}
        {frame.findings.some((item) => item.category) && <label>{t("findings.filter")}
          <select value={category} onChange={(event) => {
            setCategory(event.target.value as Category | "all");
            onSelect("");
          }}>
            <option value="all">{t("findings.all")}</option>
            {[...new Set(frame.findings.flatMap((item) => item.category ? [item.category] : []))].sort().map((key) =>
              <option key={key} value={key}>{t("category." + key)}</option>)}
          </select>
        </label>}
      </div>
    </div>
    {visible.length ? <FindingTable findings={visible} selected={selected} onSelect={onSelect}/>
      : <p>{t("findings.filtered")}</p>}
    {finding && <Review key={finding.id} finding={finding} onReview={onReview} busy={busy}/>}
  </section>;
}

export function Workspace({ report, onReview, onDelete, busy }: WorkspaceProps) {
  const [selected, setSelected] = useState("");
  return <>
    <section className="card" aria-labelledby="workspace-heading">
      <div className="section-head">
        <div><h2 id="workspace-heading">{t("workspace.title")}</h2>
          <p className="muted">{report.sample ? t("source." + (report.sample === "glare" ? "sample" : report.sample))
            : t("workspace.authorized")} · {t("detector." + report.detector)}</p>
          {report.planogram === "demo-3-v1" && <p className="muted">{t("workspace.demoLayout")}</p>}
        </div>
        <div className="actions">
          <a className="button" href={`${inspections}/${report.id}/export`} download>{t("workspace.export")}</a>
          <DeleteControls busy={busy} onDelete={onDelete}/>
        </div>
      </div>
      <Images report={report} selected={selected}/>
    </section>
    <FindingsSection report={report} busy={busy} onReview={onReview} selected={selected} onSelect={setSelected}/>
    <Comparison changes={report.comparison}/>
    <Totals frames={report.frames}/>
  </>;
}
