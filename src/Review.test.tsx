import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { Review, resultLabel } from "./Review";
import { finding } from "./test/fixtures";

describe("resultLabel", () => {
  it("keeps the model label on accept, marks reject unresolved and uses the corrected label", () => {
    expect(resultLabel("accept", "occupied", "gap")).toBe("gap");
    expect(resultLabel("reject", "occupied", "gap")).toBe("unknown");
    expect(resultLabel("correct", "occupied", "gap")).toBe("occupied");
  });
});

describe("Review", () => {
  it("sends a correction with its reason and observed category", async () => {
    const onReview = vi.fn();
    render(<Review finding={finding()} busy={false} onReview={onReview}/>);
    expect(screen.getByRole("heading", { name: "Review A1" })).toHaveFocus();
    await userEvent.selectOptions(screen.getByLabelText("Decision"), "correct");
    await userEvent.selectOptions(screen.getByLabelText("Corrected label"), "occupied");
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Reason" }), "glare");
    await userEvent.selectOptions(screen.getByRole("combobox", { name: /Observed category/ }), "drinks");
    await userEvent.click(screen.getByRole("button", { name: "Save review" }));
    expect(onReview).toHaveBeenCalledWith("before-A1", expect.objectContaining({
      version: 0, action: "correct", label: "occupied", reason: "glare", observed_category: "drinks",
    }));
  });

  it("hides the category for a gap result and shows the review history", () => {
    const event = { version: 1, created: 1, action: "accept" as const, label: "gap" as const,
      reason: "confirmed" as const, elapsed_ms: 900, observed_category: null };
    render(<Review finding={finding({ version: 1, review: event, history: [event] })} busy onReview={vi.fn()}/>);
    expect(screen.queryByRole("combobox", { name: /Observed category/ })).not.toBeInTheDocument();
    expect(screen.getByText("Version history")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Saving…" })).toBeDisabled();
  });

  it("locks the form once a finding reaches the review limit", () => {
    render(<Review finding={finding({ version: 32 })} busy={false} onReview={vi.fn()}/>);
    expect(screen.getByRole("button", { name: "Save review" })).toBeDisabled();
  });
});
