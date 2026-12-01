import { type FormEvent, useState } from "react";
import { errorText, t } from "./content";
import type { StartPayload } from "./types";
import { clearPhoto, encodePhoto, type Photo, Upload } from "./Upload";

const SOURCES = ["glare", "occlusion", "challenge-upper", "challenge-lower", "upload"] as const;
const DETECTORS = ["brightness-v1", "appearance-v1"] as const;
type Source = typeof SOURCES[number];

interface SetupProps {
  pending: boolean;
  onStart: (input: StartPayload) => Promise<boolean>;
}

async function buildInput(source: Source, before: Photo, after: Photo, authorized: boolean) {
  if (source !== "upload") return { sample: source };
  return { before: await encodePhoto(before), after: after.file ? await encodePhoto(after) : null, authorized };
}

interface UploadFieldsProps {
  before: Photo;
  after: Photo;
  authorized: boolean;
  onBefore: (photo: Photo) => void;
  onAfter: (photo: Photo) => void;
  onAuthorized: (value: boolean) => void;
}

function UploadFields({ before, after, authorized, onBefore, onAfter, onAuthorized }: UploadFieldsProps) {
  return <>
    <p>{t("source.uploadHint")}</p>
    <div className="split">
      <Upload side="before" photo={before} onChange={onBefore}/>
      <Upload side="after" photo={after} onChange={onAfter}/>
    </div>
    <label className="check"><input type="checkbox" checked={authorized}
      onChange={(event) => onAuthorized(event.target.checked)}/>{t("source.rights")}</label>
  </>;
}

export function Setup({ pending, onStart }: SetupProps) {
  const [source, setSource] = useState<Source>("glare");
  const [detector, setDetector] = useState<typeof DETECTORS[number]>("brightness-v1");
  const [before, setBefore] = useState<Photo>(clearPhoto);
  const [after, setAfter] = useState<Photo>(clearPhoto);
  const [authorized, setAuthorized] = useState(false);
  const [encoding, setEncoding] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setEncoding(true);
    try {
      const input = await buildInput(source, before, after, authorized);
      const ready = await onStart({ detector, planogram: "demo-3-v1", ...input });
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
    <form onSubmit={(event) => void submit(event)}>
      <fieldset disabled={pending || encoding} className="setup-fields">
        <legend className="sr-only">{t("source.title")}</legend>
        <div className="setup-controls">
          <label>{t("source.label")}
            <select value={source} onChange={(event) => setSource(event.target.value as Source)}>
              {SOURCES.map((key) =>
                <option key={key} value={key}>{t("source." + (key === "glare" ? "sample" : key))}</option>)}
            </select>
          </label>
          <label>{t("source.planogram")}
            <select value="demo-3-v1" onChange={() => undefined}>
              <option value="demo-3-v1">{t("planogram.demo-3-v1")}</option>
            </select>
          </label>
          <label>{t("source.detector")}
            <select value={detector} onChange={(event) => setDetector(event.target.value as typeof DETECTORS[number])}>
              {DETECTORS.map((id) => <option key={id} value={id}>{t("detector." + id)}</option>)}
            </select>
          </label>
          <button type="submit" className="primary" disabled={source === "upload" && (!authorized || !before.file)}>
            {t("source.run")}
          </button>
        </div>
        {source === "upload" && <UploadFields before={before} after={after} authorized={authorized}
          onBefore={setBefore} onAfter={setAfter} onAuthorized={setAuthorized}/>}
      </fieldset>
      {error && <p role="alert" className="error">{error}</p>}
    </form>
  </section>;
}
