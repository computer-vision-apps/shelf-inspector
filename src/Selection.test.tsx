import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, describe, expect, it, vi } from "vitest";
import { Setup } from "./Setup";
import type { StartPayload } from "./types";

beforeAll(() => {
  // jsdom has no object URLs; the component only needs a string for the <img> src.
  URL.createObjectURL = vi.fn(() => "blob:photo");
  URL.revokeObjectURL = vi.fn();
});

const png = () => new File([new Uint8Array([137, 80, 78, 71])], "shelf.png", { type: "image/png" });
const started = () => vi.fn<(input: StartPayload) => Promise<boolean>>(() => Promise.resolve(true));

const permission = () => screen.getByRole("checkbox", { name: /permission/ });
const alignment = () => screen.getByRole("checkbox", { name: /aligned each photo/ });
const run = () => screen.getByRole("button", { name: "Run inspection" });
const input = (label: string) => screen.getByLabelText<HTMLInputElement>(label);
const source = (value: string) => userEvent.selectOptions(screen.getByLabelText("Image source"), value);

async function choose(label: "Before photo" | "After photo (optional)", file: File) {
  await userEvent.upload(input(label), file);
  const image = screen.queryByAltText(label === "Before photo" ? "Before photo" : "After photo");
  if (!image) return;
  Object.defineProperty(image, "naturalWidth", { value: 800, configurable: true });
  Object.defineProperty(image, "naturalHeight", { value: 600, configurable: true });
  fireEvent.load(image);
}

async function setup(onStart = started()) {
  render(<Setup pending={false} modelsAvailable={false} onStart={onStart}/>);
  await source("upload");
  return onStart;
}

async function grant() {
  await userEvent.click(permission());
  await userEvent.click(alignment());
}

describe("photo selection", () => {
  it("cannot record permission before there is a photo to permit", async () => {
    await setup();
    expect(permission()).toBeDisabled();
    await choose("Before photo", png());
    expect(permission()).toBeEnabled();
  });

  it("withdraws permission and alignment when the pair of photos changes", async () => {
    await setup();
    await choose("Before photo", png());
    await grant();

    await choose("Before photo", png());
    expect(permission()).not.toBeChecked();
    expect(alignment()).not.toBeChecked();
    expect(run()).toBeDisabled();

    await grant();
    await choose("After photo (optional)", png());
    expect(permission()).not.toBeChecked();

    await grant();
    await userEvent.click(screen.getByRole("button", { name: "Remove after photo" }));
    expect(permission()).not.toBeChecked();
    expect(screen.queryByAltText("After photo")).not.toBeInTheDocument();
    expect(input("After photo (optional)").value).toBe("");
    expect(input("After photo (optional)")).toHaveFocus();
  });

  it("removes a photo together with its corners, permission and file selection", async () => {
    await setup();
    await choose("Before photo", png());
    await grant();
    await userEvent.click(screen.getByRole("button", { name: "Remove before photo" }));
    expect(screen.queryByAltText("Before photo")).not.toBeInTheDocument();
    expect(screen.queryByRole("group", { name: /Shelf corners/ })).not.toBeInTheDocument();
    expect(input("Before photo").files).toHaveLength(0);
    expect(permission()).not.toBeChecked();
    expect(run()).toBeDisabled();
  });

  it("empties the form after a successful inspection, so the same file can be chosen again twice", async () => {
    const onStart = await setup();
    const file = png();
    for (let attempt = 0; attempt < 2; attempt += 1) {
      await choose("Before photo", file);
      expect(screen.getByAltText("Before photo")).toBeInTheDocument();
      expect(screen.getByLabelText("Top right X")).toHaveValue(799);
      await grant();
      await userEvent.click(run());
      await waitFor(() => expect(input("Before photo").files).toHaveLength(0));
      expect(screen.queryByAltText("Before photo")).not.toBeInTheDocument();
      expect(screen.queryByRole("group", { name: /Shelf corners/ })).not.toBeInTheDocument();
      expect(input("Before photo").files).toHaveLength(0);
      expect(permission()).not.toBeChecked();
    }
    expect(onStart).toHaveBeenCalledTimes(2);
    await choose("Before photo", file);
    expect(screen.getByAltText("Before photo")).toBeInTheDocument();
  });

  it("drops an unreadable-file message when a successful inspection empties the form", async () => {
    await setup();
    await choose("Before photo", png());
    const notes = new File(["x"], "notes.txt", { type: "text/plain" });
    await userEvent.upload(input("After photo (optional)"), notes, { applyAccept: false });
    expect(screen.getByRole("alert")).toHaveTextContent(/readable JPEG or PNG/);
    await grant();
    await userEvent.click(run());
    await waitFor(() => expect(screen.queryByAltText("Before photo")).not.toBeInTheDocument());
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("discards the selection when the image source changes", async () => {
    await setup();
    const file = png();
    await choose("Before photo", file);
    await grant();
    await source("glare");
    await source("upload");
    expect(screen.queryByAltText("Before photo")).not.toBeInTheDocument();
    expect(permission()).not.toBeChecked();
    expect(run()).toBeDisabled();
    await choose("Before photo", file);
    expect(screen.getByAltText("Before photo")).toBeInTheDocument();
  });

  it("keeps alignment when only the capture time changes", async () => {
    await setup();
    await choose("Before photo", png());
    await grant();
    fireEvent.change(screen.getByLabelText("Before capture time (optional)"), { target: { value: "2026-01-02T10:00" } });
    expect(alignment()).toBeChecked();
    expect(permission()).toBeChecked();
    fireEvent.change(screen.getByLabelText("Top left X"), { target: { value: "5" } });
    expect(alignment()).not.toBeChecked();
    expect(permission()).toBeChecked();
  });

  it("keeps the photo after a recoverable error and drops the error once the photo changes", async () => {
    await setup(vi.fn(() => Promise.reject(new Error("inspection-busy"))));
    await choose("Before photo", png());
    await grant();
    fireEvent.change(screen.getByLabelText("Top left X"), { target: { value: "12" } });
    await userEvent.click(alignment());
    await userEvent.click(run());
    expect(await screen.findByRole("alert")).toHaveTextContent(/Another inspection is running/);
    expect(screen.getByAltText("Before photo")).toBeInTheDocument();
    expect(screen.getByLabelText("Top left X")).toHaveValue(12);
    expect(permission()).toBeChecked();
    await choose("Before photo", png());
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});
