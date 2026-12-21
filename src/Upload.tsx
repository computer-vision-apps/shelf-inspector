import { type ChangeEvent, type MouseEvent, type ReactNode, useEffect, useMemo, useRef, useState } from "react";
import { RequestError } from "./api";
import { t } from "./content";
import type { Point, Role, UploadPayload } from "./types";

// Phone photos are accepted up to 25 MB and shrunk in the browser before upload (the service takes 4 MiB).
const maxBytes = 25 * 1024 * 1024;
export const MAX_SIDE = 2400;

/** A chosen photo, its four shelf corners in source pixels (clockwise from top left) and an optional time. */
export interface Photo {
  file: File | null;
  points: (number | "")[][];
  captured: string;
}

export function clearPhoto(): Photo {
  return { file: null, points: [], captured: "" };
}

const acceptable = (file: File) => file.size > 0 && file.size <= maxBytes && /\.(jpe?g|png)$/i.test(file.name);

const imageCorners = (width: number, height: number) =>
  [[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]];

function Corners({ photo, size, cursor, onChange, onReset }: { photo: Photo; size: [number, number]; cursor: number;
  onChange: (photo: Photo) => void; onReset: () => void }) {
  function edit(index: number, axis: number, value: string) {
    onChange({ ...photo, points: photo.points.map((point, i) =>
      i === index ? point.map((coordinate, j) => j === axis ? (value === "" ? "" : Number(value)) : coordinate)
        : point) });
  }
  return <fieldset>
    <legend>{t("source.coords")}</legend>
    <p className="muted">{t("source.mark")}</p>
    <div className="coordinate-grid">{photo.points.map((point, index) => point.map((coordinate, axis) =>
      <label key={`${index}-${axis}`}>{t(axis ? "source.y" : "source.x", { corner: t("source.corner" + index) })}
        <input type="number" min="0" max={size[axis === 0 ? 0 : 1] - 1} step="1" value={coordinate}
          aria-current={index === cursor ? "step" : undefined}
          onChange={(event) => edit(index, axis, event.target.value)}/>
      </label>))}</div>
    <button type="button" onClick={onReset}>{t("source.reset")}</button>
  </fieldset>;
}

function CornerMarks({ points, size, cursor }: { points: Photo["points"]; size: [number, number];
  cursor: number }) {
  return <svg viewBox={`0 0 ${size[0]} ${size[1]}`} aria-hidden="true">
    <polygon className="outline selected" points={points.map((point) => point.join(",")).join(" ")}/>
    {points.map(([x, y], index) => <circle key={index} cx={x} cy={y}
      r={size[0] / 75} className={index === cursor ? "next-point" : "done-point"}/>)}
  </svg>;
}

interface UploadProps {
  side: Role;
  photo: Photo;
  onChange: (photo: Photo) => void;
}

/** The pixel size of the chosen file. It belongs to that file, so a dropped or replaced photo has none. */
function useDimensions(file: File | null) {
  const [measured, setMeasured] = useState<{ file: File; size: [number, number] } | null>(null);
  const size = measured && measured.file === file ? measured.size : null;
  const measure = (next: [number, number]) => { if (file) setMeasured({ file, size: next }); };
  return [size, measure] as const;
}

function Details({ photo, size, cursor, role, onChange, onReset }: { photo: Photo; size: [number, number];
  cursor: number; role: string; onChange: (photo: Photo) => void; onReset: () => void }) {
  return <>
    <Corners photo={photo} size={size} cursor={cursor} onChange={onChange} onReset={onReset}/>
    <label>{t("source.capture", { role })}<input type="datetime-local" value={photo.captured}
      onChange={(event) => onChange({ ...photo, captured: event.target.value })}/></label>
  </>;
}

/** The chosen photo itself. A click places the next corner; the number fields are the keyboard equivalent. */
function Preview({ url, alt, onPlace, onSize, onUnreadable, children }: { url: string; alt: string;
  onPlace: (event: MouseEvent<HTMLDivElement>) => void; onSize: (width: number, height: number) => void;
  onUnreadable: () => void; children: ReactNode }) {
  return (
    // eslint-disable-next-line jsx-a11y/click-events-have-key-events, jsx-a11y/no-static-element-interactions
    <div className="upload-image" onClick={onPlace}>
      <img src={url} alt={alt} onError={onUnreadable}
        onLoad={(event) => onSize(event.currentTarget.naturalWidth, event.currentTarget.naturalHeight)}/>
      {children}
    </div>
  );
}

export function Upload({ side, photo, onChange }: UploadProps) {
  const [size, measure] = useDimensions(photo.file);
  const [error, setError] = useState("");
  const [cursor, setCursor] = useState(0);
  const fileInput = useRef<HTMLInputElement>(null);
  const roleText = t("role." + side);
  // A removed photo must leave the native input too, or choosing the same file again raises no change event.
  useEffect(() => { if (!photo.file && fileInput.current) fileInput.current.value = ""; }, [photo.file]);
  const url = useMemo(() => photo.file ? URL.createObjectURL(photo.file) : "", [photo.file]);
  useEffect(() => () => { if (url) URL.revokeObjectURL(url); }, [url]);

  function reject() {
    if (fileInput.current) fileInput.current.value = "";
    setError(t("source.invalidFile"));
    onChange(clearPhoto());
  }

  function choose(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    setCursor(0);
    setError("");
    if (file && !acceptable(file)) reject();
    else onChange({ ...clearPhoto(), file: file ?? null });
  }

  function remove() {
    setError("");
    setCursor(0);
    onChange(clearPhoto());
    fileInput.current?.focus();
  }

  function resetCorners(width: number, height: number) {
    onChange({ ...photo, points: imageCorners(width, height) });
    setCursor(0);
  }

  function measured(width: number, height: number) {
    measure([width, height]);
    resetCorners(width, height);
  }

  // Pointer placement is a shortcut; the coordinate fields below give keyboard users the same control.
  function place(event: MouseEvent<HTMLDivElement>) {
    if (!size || photo.points.length !== 4) return;
    const bounds = event.currentTarget.getBoundingClientRect();
    const x = Math.round((event.clientX - bounds.left) / bounds.width * (size[0] - 1));
    const y = Math.round((event.clientY - bounds.top) / bounds.height * (size[1] - 1));
    onChange({ ...photo, points: photo.points.map((point, index) => index === cursor ? [x, y] : point) });
    setCursor((cursor + 1) % 4);
  }

  const ready = size && photo.points.length === 4;
  return <section className="upload">
    <label>{side === "after" ? t("source.optional") : t("source.photo", { role: roleText })}
      <input ref={fileInput} type="file" accept="image/png,image/jpeg,.png,.jpg,.jpeg" onChange={choose}/>
    </label>
    {photo.file && <button type="button" onClick={remove}>
      {t(side === "after" ? "source.removeAfter" : "source.removeBefore")}</button>}
    {error && <p role="alert">{error}</p>}
    {url && <Preview url={url} alt={t("source.photo", { role: roleText })} onPlace={place}
      onSize={measured} onUnreadable={reject}>
      {ready && <CornerMarks points={photo.points} size={size} cursor={cursor}/>}
    </Preview>}
    {size && <Details photo={photo} size={size} cursor={cursor} role={roleText} onChange={onChange}
      onReset={() => resetCorners(size[0], size[1])}/>}
  </section>;
}

function readBase64(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = typeof reader.result === "string" ? reader.result.split(",")[1] : undefined;
      if (result) resolve(result);
      else reject(new RequestError("invalid-media"));
    };
    reader.onerror = () => reject(new RequestError("invalid-media"));
    reader.readAsDataURL(blob);
  });
}

/** Shrinks a photo so its longer side is at most MAX_SIDE, honouring EXIF rotation. Returns the scale used. */
export async function shrink(file: File): Promise<{ blob: Blob; scale: number }> {
  if (typeof createImageBitmap !== "function") return { blob: file, scale: 1 };
  const bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
  const scale = Math.min(1, MAX_SIDE / Math.max(bitmap.width, bitmap.height));
  if (scale >= 1) {
    bitmap.close();
    return { blob: file, scale: 1 };
  }
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(bitmap.width * scale);
  canvas.height = Math.round(bitmap.height * scale);
  canvas.getContext("2d")?.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  bitmap.close();
  const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.9));
  if (!blob) throw new RequestError("invalid-media");
  return { blob, scale };
}

export async function encodePhoto(photo: Photo): Promise<UploadPayload> {
  const corners = photo.points.map((point) => point.map(Number));
  if (!photo.file || corners.length !== 4 || photo.points.flat().some((value) => value === "")) {
    throw new RequestError("invalid-corners");
  }
  const { blob, scale } = await shrink(photo.file);
  const scaled = corners.map(([x = 0, y = 0]) => [Math.floor(x * scale), Math.floor(y * scale)] as Point);
  return { image: await readBase64(blob), corners: scaled,
    captured_at: photo.captured ? new Date(photo.captured).toISOString() : null };
}
