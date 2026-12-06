import { t } from "./content";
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
    {t("demo.banner", { minutes: app.catalog.retention_minutes ?? 30 })}
  </div>;
}

function CatalogSetup({ app, pending }: { app: InspectionState; pending: boolean }) {
  if (!app.catalog) return null;
  return <Setup key={String(app.catalog.models_available)} pending={pending}
    modelsAvailable={app.catalog.models_available} planograms={app.catalog.planograms}
    onStart={(input) => start(app, input)}/>;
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
      <div className="status" role="status">{t("state." + state)}</div>
      <ErrorBanner error={app.error} retryId={retryId} onRetry={(id) => void app.load(id)}/>
      {report && <Workspace key={report.id} report={report} busy={busy || loading}
        onReview={(findingId, payload) => void change(app, "PATCH", "/findings/" + findingId, payload)}
        onDelete={() => void change(app, "DELETE", "")}/>}
      <History items={app.saved} activeId={report ? report.id : undefined} disabled={loading || busy}
        onOpen={(id) => open(app, id)}/>
      <CatalogEvaluation app={app}/>
    </main>
    <footer className="wrap">{t("overview.privacy")}</footer>
  </>;
}
