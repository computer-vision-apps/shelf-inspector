import React, { useEffect, useState } from "react";
import { t } from "./content";

const maxBytes = 4 * 1024 * 1024;

export function clearPhoto() {
  return { file: null, points: [], captured: "" };
}

export function Upload({ role, photo, onChange }) {
  const [url, setUrl] = useState("");
  const [size, setSize] = useState(null);
  const [error, setError] = useState("");
  const [cursor, setCursor] = useState(0);
  const roleText = t("role." + role);

  useEffect(() => {
    if (!photo.file) return;
    const next = URL.createObjectURL(photo.file);
    setUrl(next);
    return () => URL.revokeObjectURL(next);
  }, [photo.file]);

  function choose(event) {
    const file = event.target.files[0];
    setSize(null);
    setUrl("");
    setCursor(0);
    setError("");
    if (file && (!file.size || file.size > maxBytes || !/\.(jpe?g|png)$/i.test(file.name))) {
      event.target.value = "";
      setError(t("source.invalidFile"));
      onChange(clearPhoto());
      return;
    }
    onChange({ ...clearPhoto(), file: file ?? null });
  }

  function useImageCorners(width, height) {
    onChange({ ...photo, points: [[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]] });
    setCursor(0);
  }

  function place(event) {
    const bounds = event.currentTarget.getBoundingClientRect();
    const x = Math.round((event.clientX - bounds.left) / bounds.width * (size[0] - 1));
    const y = Math.round((event.clientY - bounds.top) / bounds.height * (size[1] - 1));
    onChange({ ...photo, points: photo.points.map((point, index) => index === cursor ? [x, y] : point) });
    setCursor((cursor + 1) % 4);
  }

  function edit(index, axis, value) {
    onChange({ ...photo, points: photo.points.map((point, i) =>
      i === index ? point.map((coordinate, j) => j === axis ? value : coordinate) : point) });
  }

  return <section className="upload">
    <label>{role === "after" ? t("source.optional") : t("source.photo", {role: roleText})}
      <input type="file" accept="image/png,image/jpeg,.png,.jpg,.jpeg" onChange={choose}/>
    </label>
    {error && <p role="alert">{error}</p>}
    {url && <div className="upload-image" onClick={size && photo.points.length === 4 ? place : undefined}>
      <img src={url} alt={t("source.photo", {role: roleText})} onLoad={(event) => {
        const { naturalWidth, naturalHeight } = event.currentTarget;
        setSize([naturalWidth, naturalHeight]);
        useImageCorners(naturalWidth, naturalHeight);
      }} onError={() => setError(t("source.invalidFile"))}/>
      {size && photo.points.length === 4 && <svg viewBox={"0 0 " + size.join(" ")} aria-hidden="true">
        <polygon className="outline selected" points={photo.points.map((point) => point.join(",")).join(" ")}/>
        {photo.points.map(([x, y], index) => <circle key={index} cx={x} cy={y}
          r={size[0] / 75} className={index === cursor ? "next-point" : "done-point"}/>)}
      </svg>}
    </div>}
    {size && <fieldset>
      <legend>{t("source.coords")}</legend>
      <p className="muted">{t("source.mark")}</p>
      <div className="coordinate-grid">{photo.points.map((point, index) => point.map((coordinate, axis) =>
        <label key={index + "-" + axis}>{t(axis ? "source.y" : "source.x", {corner: t("source.corner" + index)})}
          <input type="number" min="0" max={size[axis] - 1} step="1" value={coordinate}
            onChange={(event) => edit(index, axis, event.target.value)}/>
        </label>))}</div>
      <button type="button" onClick={() => useImageCorners(...size)}>{t("source.reset")}</button>
      <label>{t("source.capture", {role: roleText})}<input type="datetime-local" value={photo.captured}
        onChange={(event) => onChange({ ...photo, captured: event.target.value })}/></label>
    </fieldset>}
  </section>;
}

export async function encodePhoto(photo) {
  if (!photo.file || photo.points.length !== 4 || photo.points.flat().some((value) => value === "")) {
    throw new Error("invalid-corners");
  }
  const image = await new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result.split(",")[1]);
    reader.onerror = () => reject(new Error("invalid-media"));
    reader.readAsDataURL(photo.file);
  });
  return {image, corners: photo.points.map((point) => point.map(Number)),
    captured_at: photo.captured ? new Date(photo.captured).toISOString() : null};
}
