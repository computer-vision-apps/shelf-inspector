import React, { useState } from "react";
import { encodePhoto, clearPhoto, Upload } from "./Upload";
import { errorText, t } from "./content";

export function Setup({ pending, onStart }) {
  const [source, setSource] = useState("glare");
  const [detector, setDetector] = useState("brightness-v1");
  const [planogram, setPlanogram] = useState("demo-3-v1");
  const [before, setBefore] = useState(clearPhoto);
  const [after, setAfter] = useState(clearPhoto);
  const [authorized, setAuthorized] = useState(false);
  const [encoding, setEncoding] = useState(false);
  const [error, setError] = useState("");

  async function submit(event) {
    event.preventDefault();
    setError("");
    setEncoding(true);
    try {
      const input = source === "upload"
        ? { before: await encodePhoto(before), after: after.file ? await encodePhoto(after) : null, authorized }
        : { sample: source };
      const ready = await onStart({ detector, planogram, ...input });
      if (ready && source === "upload") {
        setSource("glare");
        setBefore(clearPhoto());
        setAfter(clearPhoto());
        setAuthorized(false);
      }
    } catch (problem) {
      setError(errorText(problem));
    } finally {
      setEncoding(false);
    }
  }

  return <section className="card setup" aria-labelledby="setup-heading">
    <h2 id="setup-heading">{t("source.title")}</h2>
    <form onSubmit={submit}>
      <fieldset disabled={pending || encoding} className="setup-fields">
        <legend className="sr-only">{t("source.title")}</legend>
        <div className="setup-controls">
          <label>{t("source.label")}
            <select value={source} onChange={(event) => setSource(event.target.value)}>
              {["glare", "occlusion", "challenge-upper", "challenge-lower", "upload"].map((key) =>
                <option key={key} value={key}>{t("source." + (key === "glare" ? "sample" : key))}</option>)}
            </select>
          </label>
          <label>{t("source.planogram")}
            <select value={planogram} onChange={(event) => setPlanogram(event.target.value)}>
              <option value="demo-3-v1">{t("planogram.demo-3-v1")}</option>
            </select>
          </label>
          <label>{t("source.detector")}
            <select value={detector} onChange={(event) => setDetector(event.target.value)}>
              {["brightness-v1", "appearance-v1"].map((id) => <option key={id} value={id}>{t("detector." + id)}</option>)}
            </select>
          </label>
          <button type="submit" className="primary" disabled={source === "upload" && (!authorized || !before.file)}>
            {t("source.run")}
          </button>
        </div>
        {source === "upload" && <>
          <p>{t("source.uploadHint")}</p>
          <div className="split">
            <Upload role="before" photo={before} onChange={setBefore}/>
            <Upload role="after" photo={after} onChange={setAfter}/>
          </div>
          <label className="check"><input type="checkbox" checked={authorized}
            onChange={(event) => setAuthorized(event.target.checked)}/>{t("source.rights")}</label>
        </>}
      </fieldset>
      {error && <p role="alert" className="error">{error}</p>}
    </form>
  </section>;
}
