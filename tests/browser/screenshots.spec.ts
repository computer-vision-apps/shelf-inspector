// Captures the user-guide screenshots and the README animation frames from the running app.
// Opt-in, because it needs the ONNX models and takes a few minutes:
//   $env:SHELF_SCREENSHOTS = "1"; npx playwright test screenshots
// Then build the animation: python -m tools.readme_gif
import { mkdir } from "node:fs/promises";
import { expect, type Page, test } from "@playwright/test";

const MEDIA = "docs/media";
const FRAMES = ".local/readme-frames";

test.skip(process.env.SHELF_SCREENSHOTS !== "1", "Set SHELF_SCREENSHOTS=1 to capture documentation screenshots.");
test.use({ viewport: { width: 1280, height: 860 } });
test.setTimeout(300_000);

async function shot(page: Page, name: string, selector: string) {
  await page.locator(selector).first().screenshot({ path: `${MEDIA}/${name}.png` });
}

async function run(page: Page, source: string, planogram = "none") {
  await page.goto("/");
  await page.getByLabel("Image source").selectOption(source);
  if (planogram !== "none") await page.getByLabel("Planogram").selectOption(planogram);
  await page.getByRole("button", { name: "Run inspection" }).click();
  await expect(page.getByRole("heading", { name: "Shelf inspection", exact: true })).toBeVisible({ timeout: 200_000 });
}

test("documentation screenshots and animation frames", async ({ page }) => {
  await mkdir(MEDIA, { recursive: true });
  await mkdir(FRAMES, { recursive: true });
  let frame = 0;
  const still = async () => page.screenshot({ path: `${FRAMES}/${String(frame++).padStart(2, "0")}.png` });

  await page.goto("/");
  await page.getByLabel("Image source").selectOption("shelf-vitamins");
  await expect(page.getByLabel("Detector")).toHaveValue("owlv2-zero-shot");
  await shot(page, "setup", ".setup");
  await still();
  await page.getByRole("button", { name: "Run inspection" }).click();
  await still();
  await expect(page.getByRole("heading", { name: "Shelf inspection", exact: true })).toBeVisible({ timeout: 200_000 });
  await page.getByRole("heading", { name: "Shelf inspection", exact: true }).scrollIntoViewIfNeeded();
  await still();
  await shot(page, "overlay", "section[aria-labelledby='workspace-heading']");
  await page.getByLabel("Image view").selectOption("rectified");
  await page.getByRole("checkbox", { name: "Show detected products" }).uncheck();
  await still();
  await page.getByRole("checkbox", { name: "Show detected products" }).check();
  await page.getByLabel("Image view").selectOption("source");
  await page.getByRole("heading", { name: "Findings" }).scrollIntoViewIfNeeded();
  await still();
  await shot(page, "findings", "section[aria-labelledby='findings-heading']");
  await page.getByRole("button", { name: "Review G1", exact: true }).click();
  await page.getByLabel("Decision").selectOption("correct");
  await page.getByLabel("Corrected label").selectOption("occupied");
  await page.getByRole("combobox", { name: "Reason", exact: true }).selectOption("occlusion");
  await page.locator(".review-editor").scrollIntoViewIfNeeded();
  await still();
  await shot(page, "review", ".review-editor");
  await page.getByRole("button", { name: "Save review" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Review saved." })).toBeVisible();
  await page.locator(".review-editor").scrollIntoViewIfNeeded();
  await still();

  await run(page, "shelf-household", "household-bay-demo");
  await page.getByRole("heading", { name: "Findings" }).scrollIntoViewIfNeeded();
  await shot(page, "misplaced", "section[aria-labelledby='findings-heading']");

  await run(page, "glare");
  await page.getByRole("heading", { name: "Before and after" }).scrollIntoViewIfNeeded();
  await shot(page, "compare", "section:has(h2:text('Before and after'))");
  await shot(page, "export", "section[aria-labelledby='workspace-heading'] .section-head");
  await page.getByText("Saved inspections", { exact: true }).click();
  await shot(page, "history", ".history");
  await shot(page, "evaluation", "section[aria-labelledby='evaluation-heading']");

  await page.goto("/");
  await page.getByLabel("Image source").selectOption("upload");
  await page.getByLabel("Detector").selectOption("owlv2-zero-shot");
  await page.getByLabel("Before photo", { exact: true }).setInputFiles("data/photos/woking-bare-shelves.jpg");
  await expect(page.getByLabel("Top left X")).toBeVisible();
  await shot(page, "upload", ".setup");
});
