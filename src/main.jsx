import React, { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { inspections, request, waitForInspection } from "./api";
import { errorText, t } from "./content";
import { Evaluation } from './Evaluation';
import { History } from './History';
import { Setup } from "./Setup";
import { Workspace } from "./Workspace";
import "./style.css";

const queryId = () => new URL(location.href).searchParams.get("inspection");

function remember(id) {
  const url = new URL(location.href);
  if (id) url.searchParams.set("inspection", id);
  else url.searchParams.delete("inspection");
  history.replaceState(null, "", url);
}

function App() {
  const [report, setReport] = useState(null);
  const [catalog, setCatalog] = useState(null);
  const [saved, setSaved] = useState([]);
  const [state, setState] = useState("idle");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const operation = useRef(null);

  useEffect(() => {
    const controller = new AbortController();
    request("/api/v1/catalog", "GET", undefined, controller.signal)
      .then(setCatalog)
      .catch((problem) => { if (!controller.signal.aborted) setError(errorText(problem)); });
    void refreshSaved(controller.signal);
    if (queryId()) void load(queryId());
    return () => {
      controller.abort();
      operation.current?.abort();
    };
  }, []);

  async function refreshSaved(signal) {
    try {
      await request("/api/v1/session", "GET", undefined, signal);
      setSaved(await request(inspections, "GET", undefined, signal));
    } catch (problem) {
      if (!signal?.aborted) setError(errorText(problem));
    }
  }

  async function load(id) {
    operation.current?.abort();
    const controller = new AbortController();
    operation.current = controller;
    setState("loading");
    setError("");
    try {
      const result = await waitForInspection(id, controller.signal);
      if (result.status === "failed") throw new Error(result.error);
      setReport(result);
      setState("ready");
      return true;
    } catch (problem) {
      if (!controller.signal.aborted) {
        setState("idle");
        setError(errorText(problem));
      }
    }
  }

  async function start(input) {
    setError("");
    setState("running");
    try {
      const pending = await request(inspections, "POST", input);
      remember(pending.id);
      setReport(null);
      const ready = await load(pending.id);
      await refreshSaved();
      return ready;
    } catch (problem) {
      setState(report ? "ready" : "idle");
      throw problem;
    }
  }

  async function change(method, path, payload) {
    setBusy(true);
    setError("");
    const base = inspections + "/" + report.id;
    try {
      const result = await request(base + path, method, payload);
      if (method === "DELETE") {
        remember(null);
        setReport(null);
        setState("deleted");
        await refreshSaved();
      } else {
        setReport(result);
        setState("saved");
      }
    } catch (problem) {
      if (problem.message === "review-conflict") {
        try {
          setReport(await request(base));
        } catch (reloadProblem) {
          setError(errorText(reloadProblem));
          return;
        }
      }
      setError(errorText(problem));
    } finally {
      setBusy(false);
    }
  }

  const loading = state === "running" || state === "loading";
  return <>
    <a className="skip" href="#main">{t("app.skip")}</a>
    <header className="mast"><div className="wrap mast-inner">
      <span className="brand"><span className="mark" aria-hidden="true"><i/><i/><i/></span>{t("app.brand")}</span>
      <span className="local">{t("app.tag")}</span>
    </div></header>
    <main className="wrap" id="main" tabIndex="-1">
      <section className="intro" aria-labelledby="intro-heading">
        <h1 id="intro-heading">{t("overview.title")}</h1>
        <p>{t("overview.description")}</p>
      </section>
      <Setup pending={loading || busy} onStart={start}/>
      <div className="status" role="status">{t("state." + state)}</div>
      {error && <div className="error" role="alert">{error}
        {!report && queryId() && !loading && <button type="button" onClick={() => load(queryId())}>{t("state.retry")}</button>}
      </div>}
      {report && <Workspace key={report.id} report={report} busy={busy || loading}
        onReview={(findingId, payload) => change("PATCH", "/findings/" + findingId, payload)}
        onDelete={() => change("DELETE", "")}/>}
      <History items={saved} activeId={report?.id} disabled={loading || busy} onOpen={(id) => {
        remember(id);
        setReport(null);
        void load(id);
      }}/>
      <Evaluation data={catalog?.evaluation} challenge={catalog?.challenge}/>
    </main>
    <footer className="wrap">{t("overview.privacy")}</footer>
  </>;
}

document.title = t("app.title");
createRoot(document.getElementById("root")).render(<App/>);
