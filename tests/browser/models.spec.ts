import { mkdir } from "node:fs/promises";
import { expect, test } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

test("find gaps in a real shelf photo with the product detector and review one", async ({ page, request }) => {
  const catalog = await (await request.get("/api/v1/catalog")).json() as { models_available: boolean };
  expect(catalog.models_available, "Export the ONNX models before running this suite").toBe(true);
  test.setTimeout(180_000);
  await page.goto("/");
  await expect(page.getByLabel("Image source")).toHaveValue("shelf-vitamins");
  await expect(page.getByRole("combobox", {name: "Detector", exact: true})).toHaveValue("owlv2-zero-shot");
  await page.getByRole("button", {name: "Run inspection"}).click();
  await expect(page.getByRole("heading", {name: "Shelf inspection", exact: true})).toBeVisible({timeout: 150_000});
  await expect(page.getByText(/products in \d+ rows/)).toBeVisible();
  await expect(page.locator(".product-outline").first()).toBeVisible();
  const first = page.getByRole("row").filter({has: page.getByRole("button", {name: "Review G1", exact: true})});
  await expect(first).toContainText("Potential shelf gap");
  await first.getByRole("button").click();
  await page.getByRole("button", {name: "Save review"}).click();
  await expect(page.getByRole("status").filter({hasText: "Review saved."})).toBeVisible();
  const result = await new AxeBuilder({page}).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(result.violations).toEqual([]);
  await mkdir(".local/evidence", {recursive: true});
  await page.screenshot({path: ".local/evidence/real-shelf.png", fullPage: true});
});

test("flag possibly misplaced products against a demo planogram", async ({ page, request }) => {
  const catalog = await (await request.get("/api/v1/catalog")).json() as { models_available: boolean };
  expect(catalog.models_available, "Export the ONNX models before running this suite").toBe(true);
  test.setTimeout(180_000);
  await page.goto("/");
  await page.getByLabel("Image source").selectOption("shelf-household");
  await page.getByLabel("Planogram").selectOption("household-bay-demo");
  await expect(page.getByText(/Invented for the Tesco household-bay sample/)).toBeVisible();
  await page.getByRole("button", {name: "Run inspection"}).click();
  await expect(page.getByRole("heading", {name: "Shelf inspection", exact: true})).toBeVisible({timeout: 150_000});
  const flagged = page.getByRole("row").filter({hasText: "Possibly misplaced"}).first();
  await expect(flagged).toContainText("Planogram expects");
  await flagged.getByRole("button").click();
  await page.getByRole("button", {name: "Save review"}).click();
  await expect(page.getByRole("status").filter({hasText: "Review saved."})).toBeVisible();
  await expect(page.getByText(/Category mismatches you recorded 1/)).toBeVisible();
});

test("an ordinary uploaded photo runs with verified weights and without a fixture layout", async ({ page }) => {
  test.setTimeout(180_000);
  await page.goto("/");
  await page.getByLabel("Image source").selectOption("upload");
  await page.getByLabel("Before photo", {exact: true}).setInputFiles("data/photos/coke-shelves.jpg");
  await page.getByRole("checkbox", {name: /permission to use/}).check();
  await expect(page.getByLabel("Planogram")).toHaveValue("none");
  await expect(page.getByRole("combobox", {name: "Detector", exact: true})).toHaveValue("owlv2-zero-shot");
  await page.getByRole("button", {name: "Run inspection"}).click();
  await expect(page.getByRole("heading", {name: "Shelf inspection", exact: true})).toBeVisible({timeout: 150_000});
  await expect(page.locator(".product-outline").first()).toBeVisible();
  const exportUrl = await page.getByRole("link", {name: /export/i}).getAttribute("href");
  expect(exportUrl).toBeTruthy();
  const response = await page.request.get(exportUrl ?? "");
  expect(response.ok()).toBe(true);
  expect(await response.json()).toMatchObject({ detector: "owlv2-zero-shot", sample: null, planogram: null });
});
