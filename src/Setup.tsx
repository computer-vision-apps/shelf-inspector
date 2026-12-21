import { type FormEvent, useState } from "react";
import { errorText, t } from "./content";
import type { PlanogramInfo, StartPayload } from "./types";
import { clearPhoto, encodePhoto, type Photo, Upload } from "./Upload";

const PHOTO_SOURCES = ["shelf-vitamins", "shelf-chiller", "shelf-household", "shelf-drinks"] as const;
const FIXTURE_SOURCES = ["glare", "occlusion", "challenge-upper", "challenge-lower"] as const;
const PRODUCT_DETECTOR = "owlv2-zero-shot";
const FACING_DETECTORS = ["brightness-v1", "appearance-v1"] as const;
type Source = typeof PHOTO_SOURCES[number] | typeof FIXTURE_SOURCES[number] | "upload";
type Detector = typeof FACING_DETECTORS[number] | typeof PRODUCT_DETECTOR;

/** Real photos need the product detector; the synthetic three-facing shelves use the facing scorers. */
export function detectorsFor(source: Source, modelsAvailable: boolean): Detector[] {
  if ((PHOTO_SOURCES as readonly string[]).includes(source)) return [PRODUCT_DETECTOR];
  if (source === "upload") return modelsAvailable ? [PRODUCT_DETECTOR, ...FACING_DETECTORS] : [...FACING_DETECTORS];
  return [...FACING_DETECTORS];
}

interface SetupProps {
  pending: boolean;
  modelsAvailable: boolean;
  planograms?: PlanogramInfo[];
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
    <p>{t("source.uploadHint")} {t("source.photoHint")}</p>
    <div className="split">
      <Upload side="before" photo={before} onChange={onBefore}/>
      <Upload side="after" photo={after} onChange={onAfter}/>
    </div>
    <label className="check"><input type="checkbox" checked={authorized}
      onChange={(event) => onAuthorized(event.target.checked)}/>{t("source.rights")}</label>
  </>;
}

function SourceSelect({ value, modelsAvailable, onChange }: { value: Source; modelsAvailable: boolean;
  onChange: (source: Source) => void }) {
  const sources: Source[] = [...(modelsAvailable ? PHOTO_SOURCES : []), ...FIXTURE_SOURCES, "upload"];
  return <label>{t("source.label")}
    <select value={value} onChange={(event) => onChange(event.target.value as Source)}>
      {sources.map((key) => <option key={key} value={key}>{t("source." + (key === "glare" ? "sample" : key))}</option>)}
    </select>
  </label>;
}

/** The source and detector choices, kept consistent: a source that cannot use the chosen detector falls back. */
function useSourceAndDetector(modelsAvailable: boolean) {
  const [source, setSource] = useState<Source>(modelsAvailable ? "shelf-vitamins" : "glare");
  const detectors = detectorsFor(source, modelsAvailable);
  const [chosen, setChosen] = useState<Detector>(detectors[0] ?? "brightness-v1");
  const detector = detectors.includes(chosen) ? chosen : detectors[0] ?? "brightness-v1";
  return { source, setSource, detectors, detector, setChosen };
}

function PlanogramSelect({ detector, value, planograms, onChange }: { detector: string; value: string;
  planograms: PlanogramInfo[]; onChange: (id: string) => void }) {
  const product = detector === PRODUCT_DETECTOR;
  const chosen = planograms.find((plan) => plan.id === value);
  return <label>{t("source.planogram")}
    <select value={product ? value : "demo-3-v1"} disabled={!product} onChange={(event) => onChange(event.target.value)}
      aria-describedby={chosen ? "planogram-note" : undefined}>
      {product ? <>
        <option value="none">{t("planogram.none")}</option>
        {planograms.map((plan) => <option key={plan.id} value={plan.id}>{plan.title}</option>)}
      </> : <option value="demo-3-v1">{t("planogram.demo-3-v1")}</option>}
    </select>
    {product && chosen && <small id="planogram-note" className="muted">{chosen.note}</small>}
  </label>;
}

export function Setup({ pending, modelsAvailable, planograms = [], onStart }: SetupProps) {
  const { source, setSource, detectors, detector, setChosen } = useSourceAndDetector(modelsAvailable);
  const [before, setBefore] = useState<Photo>(clearPhoto);
  const [after, setAfter] = useState<Photo>(clearPhoto);
  const [authorized, setAuthorized] = useState(false);
  const [encoding, setEncoding] = useState(false);
  const [error, setError] = useState("");
  const [shelfPlanogram, setShelfPlanogram] = useState("none");
  const planogram = detector === PRODUCT_DETECTOR ? shelfPlanogram : "demo-3-v1";

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setEncoding(true);
    try {
      const ready = await onStart({ detector, planogram, ...await buildInput(source, before, after, authorized) });
      if (ready && source === "upload") {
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
    {!modelsAvailable && <p className="muted">{t("source.modelsMissing")}</p>}
    <form onSubmit={(event) => void submit(event)}>
      <fieldset disabled={pending || encoding} className="setup-fields">
        <legend className="sr-only">{t("source.title")}</legend>
        <div className="setup-controls">
          <SourceSelect value={source} modelsAvailable={modelsAvailable} onChange={setSource}/>
          <label>{t("source.detector")}
            <select value={detector} onChange={(event) => setChosen(event.target.value as Detector)}>
              {detectors.map((id) => <option key={id} value={id}>{t("detector." + id)}</option>)}
            </select>
          </label>
          <PlanogramSelect detector={detector} value={shelfPlanogram} planograms={planograms}
            onChange={setShelfPlanogram}/>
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
