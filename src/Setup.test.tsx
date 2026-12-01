import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, describe, expect, it, vi } from "vitest";
import { Setup } from "./Setup";
import { clearPhoto, encodePhoto } from "./Upload";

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
    render(<Setup pending={false} onStart={onStart}/>);
    await userEvent.selectOptions(screen.getByLabelText("Image source"), "occlusion");
    await userEvent.selectOptions(screen.getByLabelText("Detector"), "appearance-v1");
    await userEvent.click(screen.getByRole("button", { name: "Run inspection" }));
    expect(onStart).toHaveBeenCalledWith({ detector: "appearance-v1", planogram: "demo-3-v1", sample: "occlusion" });
  });

  it("requires the rights confirmation, then sends the photo and its corners", async () => {
    const onStart = vi.fn(() => Promise.resolve(true));
    render(<Setup pending={false} onStart={onStart}/>);
    await chooseBefore();
    expect(screen.getByLabelText("Top right X")).toHaveValue(799);
    await userEvent.clear(screen.getByLabelText("Top left X"));
    await userEvent.type(screen.getByLabelText("Top left X"), "12");
    const run = screen.getByRole("button", { name: "Run inspection" });
    expect(run).toBeDisabled();
    await userEvent.click(screen.getByRole("checkbox", { name: /authorized/ }));
    await userEvent.click(run);
    const input = (onStart.mock.calls[0] as unknown[] | undefined)?.[0] as { before: { corners: number[][] } };
    expect(input.before.corners[0]).toEqual([12, 0]);
    await waitFor(() => expect(screen.getByLabelText("Image source")).toHaveValue("glare"));
  });

  it("rejects a file that is not a JPEG or PNG", async () => {
    render(<Setup pending={false} onStart={vi.fn(() => Promise.resolve(true))}/>);
    await userEvent.selectOptions(screen.getByLabelText("Image source"), "upload");
    const input = screen.getByLabelText("Before photo");
    await userEvent.upload(input, new File(["x"], "notes.txt", { type: "text/plain" }), { applyAccept: false });
    expect(screen.getByRole("alert")).toBeInTheDocument();
  });

  it("shows the server error when starting fails", async () => {
    render(<Setup pending={false} onStart={vi.fn(() => Promise.reject(new Error("inspection-busy")))}/>);
    await userEvent.click(screen.getByRole("button", { name: "Run inspection" }));
    expect(await screen.findByRole("alert")).toBeInTheDocument();
  });
});

describe("encodePhoto", () => {
  it("refuses a photo without four complete corners", async () => {
    await expect(encodePhoto(clearPhoto())).rejects.toThrow("invalid-corners");
    await expect(encodePhoto({ file: png(), points: [[0, 0], [1, 0], [1, 1], ["", 1]], captured: "" }))
      .rejects.toThrow("invalid-corners");
  });
});
