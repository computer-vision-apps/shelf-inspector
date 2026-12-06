import { describe, expect, it } from "vitest";
import { errorText, percent, t, validateContent } from "./content";

describe("content model", () => {
  it("interpolates named values and falls back to an empty string for unknown keys", () => {
    expect(t("review.title", { id: "A1" })).toBe("Review A1");
    expect(t("no.such.key")).toBe("");
  });

  it("maps server error codes to messages and unknown codes to the generic message", () => {
    expect(errorText(new Error("review-conflict"))).toMatch(/newer review/);
    expect(errorText(new Error("not-a-code"))).toBe(t("state.requestError"));
    expect(errorText("thrown string")).toBe(t("state.requestError"));
  });

  it("formats fractions as percentages", () => {
    expect(percent(0.5)).toBe("50%");
  });

  it("rejects locales with missing keys or different placeholders", () => {
    const base = { schemaVersion: 1, defaultLocale: "en" };
    expect(() => validateContent({ ...base, locales: { en: { a: "{x}" }, es: { a: "{y}" } } })).toThrow();
    expect(() => validateContent({ ...base, locales: { en: { a: "x", b: "y" }, es: { a: "x" } } })).toThrow();
    expect(() => validateContent({ ...base, defaultLocale: "fr", locales: { en: { a: "x" } } })).toThrow();
    expect(validateContent({ ...base, locales: { en: { a: "{x}" }, es: { a: "{x}!" } } })).toEqual({ a: "{x}" });
  });
});
