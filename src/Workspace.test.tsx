import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { Evaluation } from "./Evaluation";
import { History } from "./History";
import { catalog, finding, report } from "./test/fixtures";
import type { Frame } from "./types";
import { Workspace } from "./Workspace";

function twoFrames() {
  const base = report();
  const before = base.frames[0] as Frame;
  const after: Frame = { ...before, role: "after", captured_at: "2026-11-30T10:00:00+00:00",
    findings: [finding({ id: "after-A1", category: "drinks", prediction: "occupied", category_mismatch: true,
      review: { version: 1, created: 1, action: "correct", label: "occupied", reason: "glare", elapsed_ms: null,
        observed_category: "pantry" } })] };
  return report({ frames: [before, after], comparison: [{ facing_id: "A1", before: "gap", after: "occupied" }],
    sample: null });
}

describe("Workspace", () => {
  it("switches view, zoom, overlay, frame and category filter", async () => {
    render(<Workspace report={twoFrames()} busy={false} onReview={vi.fn()} onDelete={vi.fn()}/>);
    expect(screen.getAllByRole("img")).toHaveLength(2);
    expect(document.querySelectorAll(".outline")).toHaveLength(3);
    await userEvent.selectOptions(screen.getByLabelText("Image view"), "rectified");
    await userEvent.selectOptions(screen.getByLabelText("Zoom"), "zoomed");
    expect(screen.getAllByRole("region", { name: /Scroll to pan/ })).toHaveLength(2);
    await userEvent.click(screen.getByRole("checkbox"));
    expect(document.querySelectorAll(".outline")).toHaveLength(0);
    await userEvent.selectOptions(screen.getByLabelText("Findings image"), "after");
    expect(screen.getByText("Possible category mismatch")).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Category"), "pantry");
    expect(screen.getByText("No facings in this category.")).toBeInTheDocument();
    const comparison = screen.getByRole("table", { name: /Reviewer labels take precedence/ });
    expect(within(comparison).getByText("Appears occupied")).toBeInTheDocument();
  });

  it("shows a message when previews have expired or fail to load", () => {
    const { unmount } = render(<Workspace report={report({ preview_available: false })} busy={false}
      onReview={vi.fn()} onDelete={vi.fn()}/>);
    expect(screen.getByText(/Shelf previews have expired/)).toBeInTheDocument();
    unmount();
    const { container } = render(<Workspace report={report()} busy={false} onReview={vi.fn()} onDelete={vi.fn()}/>);
    const image = container.querySelector("image");
    if (!image) throw new Error("missing image");
    fireEvent.error(image);
    expect(screen.getByText(/Preview unavailable/)).toBeInTheDocument();
  });

  it("asks for confirmation before deleting", async () => {
    const onDelete = vi.fn();
    render(<Workspace report={report()} busy={false} onReview={vi.fn()} onDelete={onDelete}/>);
    await userEvent.click(screen.getByRole("button", { name: "Delete inspection" }));
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    await userEvent.click(screen.getByRole("button", { name: "Delete inspection" }));
    await userEvent.click(screen.getByRole("button", { name: "Confirm deletion" }));
    expect(onDelete).toHaveBeenCalledOnce();
  });
});

describe("History and Evaluation", () => {
  it("reopens a saved inspection", async () => {
    const onOpen = vi.fn();
    const { rerender } = render(<History items={[]} activeId={undefined} disabled={false} onOpen={onOpen}/>);
    expect(screen.queryByText("Saved inspections")).not.toBeInTheDocument();
    rerender(<History items={[{ id: "abcdef123", created: 1_790_000_000, status: "ready" }]} activeId={undefined}
      disabled={false} onOpen={onOpen}/>);
    await userEvent.click(screen.getByText("Saved inspections"));
    await userEvent.click(screen.getByRole("button", { name: /abcdef/ }));
    expect(onOpen).toHaveBeenCalledWith("abcdef123");
  });

  it("lists detector metrics, failures and the two-row result", () => {
    render(<Evaluation data={catalog.evaluation} challenge={catalog.challenge}/>);
    expect(screen.getAllByRole("row")).toHaveLength(3);
    expect(screen.getByText(/test-glare/)).toBeInTheDocument();
    expect(screen.getByText(/two-row/i)).toBeInTheDocument();
  });
});
