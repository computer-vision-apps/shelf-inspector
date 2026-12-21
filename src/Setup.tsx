import { type FormEvent, type Ref, useEffect, useRef, useState } from "react";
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
export function detectorsFor(source: Source, modelsAvailable: boolean, aligned = false): Detector[] {
  if ((PHOTO_SOURCES as readonly string[]).includes(source)) return modelsAvailable ? [PRODUCT_DETECTOR] : [];
  if (source === "upload") return [...(modelsAvailable ? [PRODUCT_DETECTOR] as const : []),
    ...(aligned ? FACING_DETECTORS : [])];
  return [...FACING_DETECTORS];
}

interface SetupProps {
  pending: boolean;
  modelsAvailable: boolean;
  planograms?: PlanogramInfo[];
  onStart: (input: StartPayload) => Promise<boolean>;
  onCheckModels?: () => Promise<void>;
  /** Set after a manual retry brought the form back, so keyboard users land in it. */
  focusSource?: boolean;
}

async function buildInput(source: Source, before: Photo, after: Photo, authorized: boolean) {
  if (source !== "upload") return { sample: source };
  return { before: await encodePhoto(before), after: after.file ? await encodePhoto(after) : null, authorized };
}

interface UploadFieldsProps {
  before: Photo;
  after: Photo;
  authorized: boolean;
  aligned: boolean;
  onBefore: (photo: Photo) => void;
  onAfter: (photo: Photo) => void;
  onAuthorized: (value: boolean) => void;
  onAligned: (value: boolean) => void;
}

function UploadFields({ before, after, authorized, aligned, onBefore, onAfter,
  onAuthorized, onAligned }: UploadFieldsProps) {
  return <>
    <p>{t("source.uploadHint")} {t("source.photoHint")}</p>
    <div className="split">
      <Upload side="before" photo={before} onChange={onBefore}/>
      <Upload side="after" photo={after} onChange={onAfter}/>
    </div>
    <label className="check"><input type="checkbox" checked={authorized} disabled={!before.file}
      onChange={(event) => onAuthorized(event.target.checked)}/>{t("source.rights")}</label>
    <label className="check"><input type="checkbox" checked={aligned} disabled={!before.file}
      aria-describedby="demo-layout-hint" onChange={(event) => onAligned(event.target.checked)}/>
      {t("source.alignedLayout")}</label>
    <small id="demo-layout-hint" className="muted">{t("source.alignedLayoutHint")}</small>
  </>;
}

function SourceSelect({ ref, value, modelsAvailable, onChange }: { ref: Ref<HTMLSelectElement>; value: Source;
  modelsAvailable: boolean; onChange: (source: Source) => void }) {
  const photos = modelsAvailable ? PHOTO_SOURCES : PHOTO_SOURCES.filter((sample) => sample === value);
  const sources: Source[] = [...photos, ...FIXTURE_SOURCES, "upload"];
  return <label>{t("source.label")}
    <select ref={ref} value={value} onChange={(event) => onChange(event.target.value as Source)}>
      {sources.map((key) => <option key={key} value={key}>{t("source." + (key === "glare" ? "sample" : key))}</option>)}
    </select>
  </label>;
}

/** The source and detector choices, kept consistent: a source that cannot use the chosen detector falls back. */
function useSourceAndDetector(modelsAvailable: boolean, aligned: boolean) {
  const [source, setSource] = useState<Source>(modelsAvailable ? "shelf-vitamins" : "glare");
  const detectors = detectorsFor(source, modelsAvailable, aligned);
  const [chosen, setChosen] = useState<Detector | "">("");
  const detector: Detector | "" = chosen && detectors.includes(chosen) ? chosen : detectors[0] ?? "";
  return { source, setSource, detectors, detector, setChosen };
}

function PlanogramSelect({ detector, value, planograms, onChange }: { detector: string; value: string;
  planograms: PlanogramInfo[]; onChange: (id: string) => void }) {
  const product = detector === PRODUCT_DETECTOR;
  const chosen = planograms.find((plan) => plan.id === value);
  return <label>{t("source.planogram")}
    <select value={product ? value : detector ? "demo-3-v1" : "none"} disabled={!product}
      onChange={(event) => onChange(event.target.value)}
      aria-describedby={chosen ? "planogram-note" : undefined}>
      {product || !detector ? <>
        <option value="none">{t("planogram.none")}</option>
        {product && planograms.map((plan) => <option key={plan.id} value={plan.id}>{plan.title}</option>)}
      </> : <option value="demo-3-v1">{t("planogram.demo-3-v1")}</option>}
    </select>
    {product && chosen && <small id="planogram-note" className="muted">{chosen.note}</small>}
  </label>;
}

/** The chosen photos with the permission and alignment confirmations that were given for exactly these photos. */
function usePhotos(onFileChange: () => void) {
  const [before, setBefore] = useState<Photo>(clearPhoto);
  const [after, setAfter] = useState<Photo>(clearPhoto);
  const [authorized, setAuthorized] = useState(false);
  const [aligned, setAligned] = useState(false);
  // Changes when the form is emptied, so the upload fields start fresh, including their own messages.
  const [generation, setGeneration] = useState(0);

  function change(current: Photo, set: (photo: Photo) => void, photo: Photo) {
    const replaced = photo.file !== current.file;
    if (replaced) {
      setAuthorized(false);
      onFileChange();
    }
    // Alignment describes the marked corners; the capture time does not affect it.
    if (replaced || photo.points !== current.points) setAligned(false);
    set(photo);
  }

  function clear() {
    setBefore(clearPhoto());
    setAfter(clearPhoto());
    setAuthorized(false);
    setAligned(false);
    setGeneration((value) => value + 1);
  }

  return { before, after, authorized, aligned, generation, setAuthorized, setAligned, clear,
    changeBefore: (photo: Photo) => change(before, setBefore, photo),
    changeAfter: (photo: Photo) => change(after, setAfter, photo) };
}

function useSetup({ pending, modelsAvailable, onStart }: SetupProps) {
  const [error, setError] = useState("");
  const photos = usePhotos(() => setError(""));
  const { before, after, authorized, aligned } = photos;
  const { source, setSource, detectors, detector, setChosen } = useSourceAndDetector(modelsAvailable, aligned);
  const [encoding, setEncoding] = useState(false);
  const [shelfPlanogram, setShelfPlanogram] = useState("none");
  const planogram = detector === PRODUCT_DETECTOR ? shelfPlanogram : "demo-3-v1";
  const canRun = !!detector && (source !== "upload" || (authorized && !!before.file));

  function chooseSource(value: Source) {
    if (value !== source) photos.clear();
    setSource(value);
    setError("");
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canRun || pending || encoding) return;
    setError("");
    setEncoding(true);
    try {
      const input = await buildInput(source, before, after, authorized);
      const alignment = source === "upload" && aligned && detector !== PRODUCT_DETECTOR;
      const ready = await onStart({ detector, planogram, ...input,
        ...(alignment ? { aligned_demo_layout: true } : {}) });
      if (ready && source === "upload") photos.clear();
    } catch (problem) {
      setError(errorText(problem));
    } finally {
      setEncoding(false);
    }
  }

  return { source, detectors, detector, setChosen, photos, encoding, error, setError, shelfPlanogram,
    setShelfPlanogram, canRun, chooseSource, submit };
}

function ModelSetupHelp({ busy, selectGlare, check, setError }: {
  busy: boolean; selectGlare?: () => void; check?: () => Promise<void>; setError: (value: string) => void;
}) {
  const [checking, setChecking] = useState(false);
  async function retry() {
    setChecking(true);
    try { await check?.(); setError(""); }
    catch (problem) { setError(errorText(problem)); }
    finally { setChecking(false); }
  }
  return <div className="muted">
    <p>{t("source.modelsMissing")} <a href={t("source.modelSetupUrl")}>{t("source.modelSetup")}</a></p>
    {check && <button type="button" disabled={busy || checking} onClick={() => void retry()}>
      {t(checking ? "source.checkingModels" : "source.checkModels")}</button>}
    {selectGlare && <button type="button" disabled={busy} onClick={selectGlare}>{t("source.tryGlare")}</button>}
  </div>;
}

function DetectorSelect({ value, detectors, onChange }: {
  value: Detector | ""; detectors: Detector[]; onChange: (value: Detector) => void;
}) {
  return <label>{t("source.detector")}
    <select value={value} disabled={!value} onChange={(event) => onChange(event.target.value as Detector)}>
      {!value && <option value="">{t("source.noDetector")}</option>}
      {detectors.map((id) => <option key={id} value={id}>{t("detector." + id)}</option>)}
    </select>
  </label>;
}

export function Setup(props: SetupProps) {
  const { pending, modelsAvailable, planograms = [], onCheckModels, focusSource } = props;
  const form = useSetup(props);
  const sourceSelect = useRef<HTMLSelectElement>(null);
  // The retry button has gone; only take focus if the person has not moved on to something else.
  useEffect(() => {
    if (focusSource && document.activeElement === document.body) sourceSelect.current?.focus();
  }, [focusSource]);
  const { source, canRun, detector, error } = form;
  const busy = pending || form.encoding;
  return <section className="card setup" aria-labelledby="setup-heading">
    <h2 id="setup-heading">{t("source.title")}</h2>
    {(!modelsAvailable || error === t("error.models-missing")) && <ModelSetupHelp busy={busy} check={onCheckModels}
      selectGlare={source === "glare" ? undefined : () => form.chooseSource("glare")} setError={form.setError}/>}
    <form onSubmit={(event) => void form.submit(event)}>
      <fieldset disabled={busy} className="setup-fields">
        <legend className="sr-only">{t("source.title")}</legend>
        <div className="setup-controls">
          <SourceSelect ref={sourceSelect} value={source} modelsAvailable={modelsAvailable}
            onChange={form.chooseSource}/>
          <DetectorSelect value={detector} detectors={form.detectors} onChange={form.setChosen}/>
          <PlanogramSelect detector={detector} value={form.shelfPlanogram} planograms={planograms}
            onChange={form.setShelfPlanogram}/>
          <button type="submit" className="primary" disabled={!canRun}>{t("source.run")}</button>
        </div>
        {source === "upload" && <UploadFields key={form.photos.generation}
          before={form.photos.before} after={form.photos.after}
          authorized={form.photos.authorized} aligned={form.photos.aligned} onAligned={form.photos.setAligned}
          onAuthorized={form.photos.setAuthorized} onBefore={form.photos.changeBefore}
          onAfter={form.photos.changeAfter}/>}
      </fieldset>
      {error && <p role="alert" className="error">{error}</p>}
    </form>
  </section>;
}
