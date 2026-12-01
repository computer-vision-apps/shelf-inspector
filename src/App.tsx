import { t } from "./content";
import { Evaluation } from "./Evaluation";
import { History } from "./History";
import { Setup } from "./Setup";
import { change, open, queryId, start, useInspection } from "./useInspection";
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

export function App() {
  const app = useInspection();
  const { report, state, busy } = app;
  const loading = state === "running" || state === "loading";
  const retryId = !report && !loading ? queryId() : null;
  return <>
    <a className="skip" href="#main">{t("app.skip")}</a>
    <Masthead/>
    <main className="wrap" id="main" tabIndex={-1}>
      <section className="intro" aria-labelledby="intro-heading">
        <h1 id="intro-heading">{t("overview.title")}</h1>
        <p>{t("overview.description")}</p>
      </section>
      <Setup pending={loading || busy} onStart={(input) => start(app, input)}/>
      <div className="status" role="status">{t("state." + state)}</div>
      <ErrorBanner error={app.error} retryId={retryId} onRetry={(id) => void app.load(id)}/>
      {report && <Workspace key={report.id} report={report} busy={busy || loading}
        onReview={(findingId, payload) => void change(app, "PATCH", "/findings/" + findingId, payload)}
        onDelete={() => void change(app, "DELETE", "")}/>}
      <History items={app.saved} activeId={report ? report.id : undefined} disabled={loading || busy}
        onOpen={(id) => open(app, id)}/>
      {app.catalog && <Evaluation data={app.catalog.evaluation} challenge={app.catalog.challenge}/>}
    </main>
    <footer className="wrap">{t("overview.privacy")}</footer>
  </>;
}
