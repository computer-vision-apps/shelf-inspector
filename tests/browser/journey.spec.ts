import { mkdir, readFile, writeFile } from "node:fs/promises";
import { expect, type Page, test } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

interface ExportedReport {
  frames: { findings: { history: { elapsed_ms: number }[] }[] }[];
  comparison: unknown[];
}

async function inspect(page: Page, source = "glare") {
  await page.goto("/");
  await page.getByLabel("Image source").selectOption(source);
  await page.getByRole("button", {name: "Run inspection"}).click();
  await expect(page.getByRole("heading", {name: "Shelf inspection", exact: true})).toBeVisible();
}

test("correct a glare false alarm by keyboard, reload, compare and export", async ({ page }) => {
  const issues: string[] = [];
  page.on("pageerror", (error) => issues.push(String(error)));
  await inspect(page);
  await expect(page.getByRole("img", {name: /^Before photo/})).toBeVisible();
  await expect(page.locator(".viewer .outline")).toHaveCount(6);
  const row = page.getByRole("row").filter({has: page.getByRole("button", {name: "Review A1", exact: true})});
  await expect(row).toContainText("Potential shelf gap");
  const start = performance.now();
  await row.getByRole("button").focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", {name: "Review A1"})).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(page.getByLabel("Decision")).toBeFocused();
  await page.keyboard.press("End");
  await page.keyboard.press("Tab");
  await expect(page.getByLabel("Corrected label")).toHaveValue("occupied");
  await page.keyboard.press("Tab");
  await page.keyboard.press("g");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("combobox", {name: "Category you see (optional)"})).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("button", {name: "Save review"})).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("status").filter({hasText: "Review saved."})).toBeVisible();
  const seconds = performance.now() - start;
  await page.reload();
  await expect(row).toContainText("Appears occupied");
  await expect(row).toContainText("Potential shelf gap");
  await expect(page.getByRole("heading", {name: "Before and after"})).toBeVisible();
  await page.getByLabel("Image view").selectOption("rectified");
  await page.getByLabel("Zoom").selectOption("zoomed");
  await expect(page.locator(".viewer.magnified")).toHaveCount(2);
  await page.getByLabel("Zoom").selectOption("fit");
  await page.getByLabel("Image view").selectOption("source");
  const download = page.waitForEvent("download");
  await page.getByRole("link", {name: "Export findings"}).click();
  const exported = await download;
  expect(exported.suggestedFilename()).toBe("shelf-findings.json");
  const report = JSON.parse(await readFile(await exported.path(), "utf8")) as ExportedReport;
  const reviewed = report.frames[0]?.findings[0];
  expect(reviewed?.history[0]).toMatchObject({version: 1, action: "correct", reason: "glare", label: "occupied"});
  expect(report.comparison[0]).toMatchObject({before: "occupied", after: "occupied"});
  expect(issues).toEqual([]);
  const result = await new AxeBuilder({page}).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(result.violations).toEqual([]);
  await mkdir(".local/evidence", {recursive: true});
  await page.screenshot({path: ".local/evidence/review.png", fullPage: true});
  await writeFile(".local/evidence/review-time.json", JSON.stringify({
    playwright_end_to_end_ms: Math.round(seconds), saved_editor_ms: reviewed?.history[0]?.elapsed_ms
  }, null, 2) + "\n");
});

test("narrow reflow, occlusion miss, and deletion", async ({ page }) => {
  await page.setViewportSize({width: 320, height: 820});
  await inspect(page, "occlusion");
  await expect(page.locator(".viewer")).toHaveCount(1);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
  const a2 = page.getByRole("row").filter({has: page.getByRole("button", {name: "Review A2", exact: true})});
  await expect(a2).toContainText("Appears occupied");
  await a2.getByRole("button").click();
  await page.getByLabel("Decision").selectOption("correct");
  await page.getByLabel("Corrected label").selectOption("gap");
  await page.getByRole("combobox", {name: "Reason", exact: true}).selectOption("occlusion");
  await page.getByRole("button", {name: "Save review"}).click();
  await expect(a2).toContainText("Potential shelf gap");
  await mkdir(".local/evidence", {recursive: true});
  await page.screenshot({path: ".local/evidence/occlusion-narrow.png", fullPage: true});
  await page.getByRole("button", {name: "Delete inspection"}).click();
  await page.getByRole("button", {name: "Confirm deletion"}).click();
  await expect(page.getByRole("status")).toHaveText("Inspection deleted.");
});

test("switch detector, reopen a saved run, and recover a stale review", async ({ page }) => {
  await inspect(page);
  const baseline = new URL(page.url()).searchParams.get("inspection") ?? "";
  await page.getByRole("combobox", {name: "Detector", exact: true}).selectOption("appearance-v1");
  await page.getByRole("button", {name: "Run inspection"}).click();
  await expect(page.getByText("Synthetic glare comparison · Appearance classifier")).toBeVisible();
  const row = page.getByRole("row").filter({has: page.getByRole("button", {name: "Review A1", exact: true})});
  await expect(row).toContainText("Appears occupied");
  await page.getByText("Saved inspections", {exact: true}).click();
  await page.getByRole("button", {name: new RegExp(baseline.slice(0, 6))}).click();
  await expect(row).toContainText("Potential shelf gap");
  await row.getByRole("button").click();
  const path = "/api/v1/shelf-inspections/" + baseline + "/findings/before-A1";
  const other = await page.request.patch(path, {data: {version: 0, action: "reject", reason: "glare"}});
  expect(other.status()).toBe(200);
  await page.getByRole("button", {name: "Save review"}).click();
  await expect(page.getByRole("alert")).toContainText("Someone saved a newer review");
  await expect(row).toContainText("Unresolved");
  await page.getByRole("button", {name: "Save review"}).click();
  await expect(page.getByRole("status")).toHaveText("Review saved.");
});

test("flag a category mismatch and process both shelf heights", async ({ page }) => {
  await inspect(page, "challenge-upper");
  await expect(page.getByText("Two-row shelf challenge", {exact: true})).toBeVisible();
  const a3 = page.getByRole("row").filter({has: page.getByRole("button", {name: "Review A3", exact: true})});
  await expect(a3).toContainText("Appears occupied");
  await a3.getByRole("button").click();
  await page.getByRole("combobox", {name: "Category you see (optional)"}).selectOption("pantry");
  await page.getByRole("button", {name: "Save review"}).click();
  await page.reload();
  await expect(a3).toContainText("You recorded a different category");
  await expect(page.getByText("Synthetic two-row shelf · upper row · Brightness baseline")).toBeVisible();
  await expect(page.getByText(/Category mismatches you recorded 1/)).toBeVisible();
  await mkdir(".local/evidence", {recursive: true});
  await page.screenshot({path: ".local/evidence/category-review.png", fullPage: true});
  await page.getByRole("combobox", {name: "Image source"}).selectOption("challenge-lower");
  await page.getByRole("button", {name: "Run inspection"}).click();
  const a1 = page.getByRole("row").filter({has: page.getByRole("button", {name: "Review A1", exact: true})});
  await expect(a1).toContainText("Potential shelf gap");
  await expect(page.getByText(/Category mismatches you recorded 0/)).toBeVisible();
});

test("your own photo with keyboard-editable corners", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Image source").selectOption("upload");
  const run = page.getByRole("button", {name: "Run inspection"});
  await page.getByLabel("Before photo", {exact: true}).setInputFiles("data/fixtures/glare-before.png");
  await expect(page.getByLabel("Top left X")).toBeVisible();
  await page.getByLabel("Top left X").fill("84");
  await expect(run).toBeDisabled();
  await page.getByRole("checkbox", {name: /permission to use/}).check();
  await expect(run).toBeDisabled();
  await page.getByRole("checkbox", {name: /aligned each photo/}).check();
  await run.click();
  await expect(page.getByRole("heading", {name: "Shelf inspection", exact: true})).toBeVisible();
  await expect(page.getByText("Your photos", {exact: false}).last()).toBeVisible();
});

test("an ordinary photo waits for verified models and the synthetic example stays available", async ({ page }) => {
  const submissions: string[] = [];
  page.on("request", (request) => {
    if (request.method() === "POST" && request.url().endsWith("/api/v1/shelf-inspections")) {
      submissions.push(request.postData() ?? "");
    }
  });
  await page.goto("/");
  await page.getByLabel("Image source").selectOption("upload");
  await page.getByLabel("Before photo", {exact: true}).setInputFiles("data/photos/coke-shelves.jpg");
  await expect(page.getByLabel("Top left X")).toBeVisible();
  await page.getByRole("checkbox", {name: /permission to use/}).check();
  await expect(page.getByLabel("Planogram")).toHaveValue("none");
  const run = page.getByRole("button", {name: "Run inspection"});
  await expect(run).toBeDisabled();
  await page.getByRole("button", {name: "Check model availability again"}).click();
  await expect(page.getByRole("button", {name: "Check model availability again"})).toBeEnabled();
  await expect(page.getByLabel("Top left X")).toBeVisible();
  expect(submissions).toEqual([]);
  await page.getByRole("button", {name: "Choose the synthetic glare example"}).focus();
  await page.keyboard.press("Enter");
  await run.click();
  await expect(page.getByRole("heading", {name: "Shelf inspection", exact: true})).toBeVisible();
  expect(submissions).toHaveLength(1);
  expect(submissions[0]).toContain('"sample":"glare"');
});

for (const width of [1280, 320]) {
  test(`reject a corrupt photo, recover and cancel deletion at ${width}px`, async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (error) => errors.push(error.message));
    await page.setViewportSize({width, height: 820});
    await page.goto("/");
    await page.getByLabel("Image source").selectOption("upload");
    const input = page.getByLabel("Before photo", {exact: true});
    const run = page.getByRole("button", {name: "Run inspection"});
    await input.setInputFiles({name: "broken.png", mimeType: "image/png", buffer: Buffer.from("not a photo")});
    await expect(page.getByRole("alert")).toHaveText("Choose a readable JPEG or PNG up to 25 MB.");
    await expect(page.getByRole("checkbox", {name: /permission to use/})).toBeDisabled();
    await expect(run).toBeDisabled();

    await input.setInputFiles("data/fixtures/glare-before.png");
    await expect(page.getByLabel("Top left X")).toBeVisible();
    await page.getByRole("checkbox", {name: /permission to use/}).check();
    await page.getByRole("checkbox", {name: /aligned each photo/}).check();
    await run.click();
    await expect(page.getByRole("heading", {name: "Shelf inspection", exact: true})).toBeVisible();
    await expect(page.getByRole("alert")).toHaveCount(0);
    await page.getByRole("button", {name: "Delete inspection"}).click();
    await page.getByRole("button", {name: "Cancel", exact: true}).click();
    await expect(page.getByRole("button", {name: "Delete inspection"})).toBeVisible();
    const saved = page.url();
    await page.reload();
    await expect(page.getByRole("heading", {name: "Shelf inspection", exact: true})).toBeVisible();
    expect(page.url()).toBe(saved);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    expect(errors).toEqual([]);
  });
}
