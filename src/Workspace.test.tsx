import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { Evaluation } from "./Evaluation";
import { History } from "./History";
import { catalog, finding, report, shelfReport } from "./test/fixtures";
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
    expect(screen.getByText("You recorded a different category")).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Category"), "drinks");
    await userEvent.selectOptions(screen.getByLabelText("Findings image"), "before");
    expect(screen.getByText("No findings in this category.")).toBeInTheDocument();
    const comparison = screen.getByRole("table", { name: /Your review replaces/ });
    expect(within(comparison).getByText("Appears occupied")).toBeInTheDocument();
  });

  it("shows a message when previews have expired or fail to load", () => {
    const { unmount } = render(<Workspace report={report({ preview_available: false })} busy={false}
      onReview={vi.fn()} onDelete={vi.fn()}/>);
    expect(screen.getByText(/photo previews have expired/)).toBeInTheDocument();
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
    render(<Evaluation data={catalog.evaluation} challenge={catalog.challenge} real={catalog.real}/>);
    expect(screen.getAllByRole("row")).toHaveLength(3 + 6);
    expect(screen.getByText("AP at IoU 0.5")).toBeInTheDocument();
    expect(screen.getByText(/test-glare/)).toBeInTheDocument();
    expect(screen.getByText(/two-row/i)).toBeInTheDocument();
  });
});

describe("Workspace for a real photo", () => {
  it("shows gap rows, detected products and before/after totals", async () => {
    const { container } = render(<Workspace report={shelfReport()} busy={false} onReview={vi.fn()}
      onDelete={vi.fn()}/>);
    expect(screen.getByText("Row 2")).toBeInTheDocument();
    expect(screen.getByText("Bare shelf")).toBeInTheDocument();
    expect(screen.getByText(/1 products in 2 rows · found in 4.2 s/)).toBeInTheDocument();
    expect(screen.queryByLabelText("Category")).not.toBeInTheDocument();
    expect(container.querySelectorAll(".product-outline")).toHaveLength(1);
    await userEvent.selectOptions(screen.getByLabelText("Image view"), "rectified");
    expect(container.querySelectorAll(".product-outline")).toHaveLength(1);
    await userEvent.click(screen.getByRole("checkbox", { name: "Show detected products" }));
    expect(container.querySelectorAll(".product-outline")).toHaveLength(0);
    const totals = screen.getByRole("table", { name: /Counts after applying reviewer labels/ });
    expect(within(totals).getByRole("row", { name: /Potential gaps 2 1/ })).toBeInTheDocument();
  });
});

describe("possibly misplaced findings", () => {
  it("says what the planogram expects and what the product looks like, and preselects that category", async () => {
    const base = shelfReport();
    const frame = base.frames[0];
    if (!frame) throw new Error("fixture");
    const flagged = finding({ id: "before-P1", facing_id: "P1", kind: "misplaced", category: "drinks",
      matched_category: "household", prediction: "occupied", reason: "category-mismatch", uncertain: false });
    const report = { ...base, frames: [{ ...frame, findings: [flagged] }] };
    render(<Workspace report={report} busy={false} onReview={vi.fn()} onDelete={vi.fn()}/>);
    expect(screen.getByText("Planogram expects Drinks")).toBeInTheDocument();
    expect(screen.getByText("Possibly misplaced")).toBeInTheDocument();
    expect(screen.getByText("Looks like Household")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Review P1" }));
    expect(screen.getByRole("combobox", { name: /Category you see/ })).toHaveValue("household");
  });
});
