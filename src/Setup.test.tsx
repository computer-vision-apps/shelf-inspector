import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, describe, expect, it, vi } from "vitest";
import { detectorsFor, Setup } from "./Setup";
import { clearPhoto, encodePhoto, shrink } from "./Upload";

beforeAll(() => {
  // jsdom has no object URLs; the component only needs a string for the <img> src.
  URL.createObjectURL = vi.fn(() => "blob:photo");
  URL.revokeObjectURL = vi.fn();
});

const png = () => new File([new Uint8Array([137, 80, 78, 71])], "shelf.png", { type: "image/png" });

async function chooseBefore() {
  await userEvent.selectOptions(screen.getByLabelText("Image source"), "upload");
  await userEvent.upload(screen.getByLabelText("Before photo"), png());
  const image = await screen.findByAltText("Before photo");
  Object.defineProperty(image, "naturalWidth", { value: 800 });
  Object.defineProperty(image, "naturalHeight", { value: 600 });
  fireEvent.load(image);
}

describe("Setup", () => {
  it("starts a sample inspection with the chosen detector", async () => {
    const onStart = vi.fn(() => Promise.resolve(true));
    render(<Setup pending={false} modelsAvailable={false} onStart={onStart}/>);
    await userEvent.selectOptions(screen.getByLabelText("Image source"), "occlusion");
    await userEvent.selectOptions(screen.getByLabelText("Detector"), "appearance-v1");
    await userEvent.click(screen.getByRole("button", { name: "Run inspection" }));
    expect(onStart).toHaveBeenCalledWith({ detector: "appearance-v1", planogram: "demo-3-v1", sample: "occlusion" });
  });

  it("requires the rights confirmation, then sends the photo and its corners", async () => {
    const onStart = vi.fn(() => Promise.resolve(true));
    render(<Setup pending={false} modelsAvailable={false} onStart={onStart}/>);
    await chooseBefore();
    expect(screen.getByLabelText("Top right X")).toHaveValue(799);
    await userEvent.clear(screen.getByLabelText("Top left X"));
    await userEvent.type(screen.getByLabelText("Top left X"), "12");
    const run = screen.getByRole("button", { name: "Run inspection" });
    expect(run).toBeDisabled();
    await userEvent.click(screen.getByRole("checkbox", { name: /permission/ }));
    expect(run).toBeDisabled();
    await userEvent.click(screen.getByRole("checkbox", { name: /align.*three.demo facings/i }));
    await userEvent.click(run);
    await waitFor(() => expect(onStart).toHaveBeenCalled());
    const input = (onStart.mock.calls[0] as unknown[] | undefined)?.[0] as { before: { corners: number[][] } };
    expect(input.before.corners[0]).toEqual([12, 0]);
    expect(input).toMatchObject({ aligned_demo_layout: true });
    await waitFor(() => expect(screen.getByRole("checkbox", { name: /permission/ })).not.toBeChecked());
  });

  it("rejects a file that is not a JPEG or PNG", async () => {
    render(<Setup pending={false} modelsAvailable={false} onStart={vi.fn(() => Promise.resolve(true))}/>);
    await userEvent.selectOptions(screen.getByLabelText("Image source"), "upload");
    const input = screen.getByLabelText("Before photo");
    await userEvent.upload(input, new File(["x"], "notes.txt", { type: "text/plain" }), { applyAccept: false });
    expect(screen.getByRole("alert")).toBeInTheDocument();
  });

  it("shows the server error when starting fails", async () => {
    render(<Setup pending={false} modelsAvailable={false} onStart={vi.fn(() => Promise.reject(new Error("inspection-busy")))}/>);
    await userEvent.click(screen.getByRole("button", { name: "Run inspection" }));
    expect(await screen.findByRole("alert")).toBeInTheDocument();
  });
});

describe("Setup with the product detector installed", () => {
  it("starts on a real photo with the product detector and offers it for uploads", async () => {
    const onStart = vi.fn(() => Promise.resolve(true));
    render(<Setup pending={false} modelsAvailable onStart={onStart}/>);
    expect(screen.getByLabelText("Image source")).toHaveValue("shelf-vitamins");
    expect(screen.getByLabelText("Detector")).toHaveValue("owlv2-zero-shot");
    await userEvent.click(screen.getByRole("button", { name: "Run inspection" }));
    expect(onStart).toHaveBeenCalledWith({ detector: "owlv2-zero-shot", planogram: "none", sample: "shelf-vitamins" });
    await userEvent.selectOptions(screen.getByLabelText("Image source"), "glare");
    expect(screen.getByLabelText("Detector")).toHaveValue("brightness-v1");
    await userEvent.selectOptions(screen.getByLabelText("Image source"), "upload");
    expect(screen.getAllByRole("option", { name: /Product detector/ })).toHaveLength(1);
  });
});

describe("detectorsFor", () => {
  it("pairs real photos with the product detector and fixtures with the facing scorers", () => {
    expect(detectorsFor("shelf-drinks", true)).toEqual(["owlv2-zero-shot"]);
    expect(detectorsFor("glare", true)).toEqual(["brightness-v1", "appearance-v1"]);
    expect(detectorsFor("upload", false)).toEqual([]);
    expect(detectorsFor("upload", false, true)).toEqual(["brightness-v1", "appearance-v1"]);
  });
});

describe("encodePhoto", () => {
  it("refuses a photo without four complete corners", async () => {
    await expect(encodePhoto(clearPhoto())).rejects.toThrow("invalid-corners");
    await expect(encodePhoto({ file: png(), points: [[0, 0], [1, 0], [1, 1], ["", 1]], captured: "" }))
      .rejects.toThrow("invalid-corners");
  });
});

describe("shrink", () => {
  it("keeps small photos as they are and scales large ones and their corners", async () => {
    const close = vi.fn();
    vi.stubGlobal("createImageBitmap", vi.fn(() => Promise.resolve({ width: 4800, height: 3600, close })));
    const drawImage = vi.fn();
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(
      { drawImage } as unknown as CanvasRenderingContext2D);
    vi.spyOn(HTMLCanvasElement.prototype, "toBlob").mockImplementation(function (callback) {
      callback(new Blob(["jpeg"], { type: "image/jpeg" }));
    });
    const result = await shrink(png());
    expect(result.scale).toBe(0.5);
    expect(drawImage).toHaveBeenCalledWith(expect.anything(), 0, 0, 2400, 1800);
    const payload = await encodePhoto({ file: png(), points: [[0, 0], [4799, 0], [4799, 3599], [0, 3599]],
      captured: "" });
    expect(payload.corners[2]).toEqual([2399, 1799]);
    vi.stubGlobal("createImageBitmap", vi.fn(() => Promise.resolve({ width: 800, height: 600, close })));
    expect((await shrink(png())).scale).toBe(1);
    expect(close).toHaveBeenCalled();
  });
});

describe("planogram choice", () => {
  it("offers shelf planograms with the product detector and sends the chosen one", async () => {
    const onStart = vi.fn(() => Promise.resolve(true));
    render(<Setup pending={false} modelsAvailable
      planograms={[{ id: "household-bay-demo", title: "Household bay · demo layout", note: "Invented." }]}
      onStart={onStart}/>);
    await userEvent.selectOptions(screen.getByLabelText("Planogram"), "household-bay-demo");
    expect(screen.getByText("Invented.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Run inspection" }));
    expect(onStart).toHaveBeenCalledWith(expect.objectContaining({ planogram: "household-bay-demo" }));
    await userEvent.selectOptions(screen.getByLabelText("Image source"), "glare");
    expect(screen.getByLabelText("Planogram")).toBeDisabled();
  });
});
