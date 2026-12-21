import { locale, t } from "./content";
import { Evaluation } from "./Evaluation";
import { History } from "./History";
import { Setup } from "./Setup";
import { change, type InspectionState, open, queryId, start, useInspection } from "./useInspection";
import { Workspace } from "./Workspace";

function Masthead() {
  return <header className="mast"><div className="wrap mast-inner">
    <span className="brand"><span className="mark" aria-hidden="true"><i/><i/><i/></span>{t("app.brand")}</span>
    <span className="local">{t("app.tag")}</span>
  </div></header>;
}

function ErrorBanner({ error, retryId, onRetry }: { error: string; retryId: string | null;
  onRetry: (id: string) => void }) {
  if (!error) return null;
  return <div className="error" role="alert">{error}
    {retryId && <button type="button" onClick={() => onRetry(retryId)}>{t("state.retry")}</button>}
  </div>;
}

function DemoBanner({ app }: { app: InspectionState }) {
  if (app.catalog?.mode !== "demo") return null;
  return <div className="demo-banner" role="note">
    {t("demo.banner")}
  </div>;
}

/** Stands in for the form until the server's options are known; nothing can be submitted from here. */
function CatalogUnavailable({ app }: { app: InspectionState }) {
  const { catalogError: error, catalogChecking: checking } = app;
  return <section className="card setup" aria-labelledby="setup-heading">
    <h2 id="setup-heading">{t("source.title")}</h2>
    {error ? <p key="failed" role="alert" className="error">{t("catalog.failed")} {error}</p>
      : <p key="loading" className="muted">{t("catalog.loading")}</p>}
    {(error || checking) && <button type="button" aria-disabled={checking}
      onClick={() => { if (!checking) void app.retryCatalog(); }}>{t("catalog.retry")}</button>}
  </section>;
}

function CatalogSetup({ app, pending }: { app: InspectionState; pending: boolean }) {
  if (!app.catalog) return <CatalogUnavailable app={app}/>;
  return <Setup pending={pending} focusSource={app.catalogRecovered}
    modelsAvailable={app.catalog.models_available} planograms={app.catalog.planograms}
    onStart={(input) => start(app, input)} onCheckModels={() => app.refreshCatalog()}/>;
}

/** Says what is happening. It stays quiet rather than asking for a choice while there is nothing to choose. */
function Status({ app }: { app: InspectionState }) {
  const nothingToChoose = app.state === "idle" && !app.catalog;
  return <div className="status" role="status">{nothingToChoose ? "" : t("state." + app.state)}</div>;
}

function SavedListError({ app }: { app: InspectionState }) {
  if (!app.savedError) return null;
  return <div className="error" role="alert">{t("history.loadFailed")} {app.savedError}
    <button type="button" onClick={() => void app.refreshSaved()}>{t("history.retry")}</button>
  </div>;
}

function retention(minutes: number, useDays = false) {
  const day = useDays && minutes >= 1440 && minutes % 1440 === 0;
  const hour = minutes >= 60 && minutes % 60 === 0;
  const unit = day ? "day" : hour ? "hour" : "minute";
  return new Intl.NumberFormat(locale, { style: "unit", unit, unitDisplay: "long" })
    .format(minutes / (day ? 1440 : hour ? 60 : 1));
}

function PrivacyFooter({ app }: { app: InspectionState }) {
  const { catalog } = app;
  return <footer className="wrap">{t("overview.privacy")}
    {catalog && <> {t("overview.retention", {
      previews: retention(catalog.preview_retention_minutes), records: retention(catalog.retention_minutes, true),
    })}</>}
  </footer>;
}

function CatalogEvaluation({ app }: { app: InspectionState }) {
  if (!app.catalog) return null;
  return <Evaluation data={app.catalog.evaluation} challenge={app.catalog.challenge} real={app.catalog.real}/>;
}

export function App() {
  const app = useInspection();
  const { report, state, busy } = app;
  const loading = state === "running" || state === "loading";
  const retryId = !report && !loading ? queryId() : null;
  return <>
    <a className="skip" href="#main">{t("app.skip")}</a>
    <Masthead/>
    <DemoBanner app={app}/>
    <main className="wrap" id="main" tabIndex={-1}>
      <section className="intro" aria-labelledby="intro-heading">
        <h1 id="intro-heading">{t("overview.title")}</h1>
        <p>{t("overview.description")}</p>
      </section>
      <CatalogSetup app={app} pending={loading || busy}/>
      <Status app={app}/>
      <ErrorBanner error={app.error} retryId={retryId} onRetry={(id) => void app.load(id)}/>
      {report && <Workspace key={report.id} report={report} busy={busy || loading}
        onReview={(findingId, payload) => void change(app, "PATCH", "/findings/" + findingId, payload)}
        onDelete={() => void change(app, "DELETE", "")}/>}
      <SavedListError app={app}/>
      <History items={app.saved} activeId={report ? report.id : undefined} disabled={loading || busy}
        onOpen={(id) => open(app, id)}/>
      <CatalogEvaluation app={app}/>
    </main>
    <PrivacyFooter app={app}/>
  </>;
}
