import { expect, type Page, test } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

const BEFORE = "data/fixtures/glare-before.png";
const AFTER = "data/fixtures/glare-after.png";
const CATALOG = "**/api/v1/catalog";

const heading = (page: Page) => page.getByRole("heading", { name: "Shelf inspection", exact: true });
// Exact, so that the viewer of a finished inspection ("Before photo. Every outlined …") is not matched.
const preview = (page: Page, name: string) => page.getByRole("img", { name, exact: true });
const permission = (page: Page) => page.getByRole("checkbox", { name: /permission to use/ });
const alignment = (page: Page) => page.getByRole("checkbox", { name: /aligned each photo/ });
const run = (page: Page) => page.getByRole("button", { name: "Run inspection" });
const beforeInput = (page: Page) => page.getByLabel("Before photo", { exact: true });
const afterInput = (page: Page) => page.getByLabel("After photo (optional)", { exact: true });
const chosen = (locator: ReturnType<typeof beforeInput>) =>
  locator.evaluate((element) => (element as HTMLInputElement).files?.length ?? 0);
const overflow = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth - innerWidth);

/** Counts inspection submissions that actually leave the page. */
function submissions(page: Page) {
  const seen: string[] = [];
  page.on("request", (request) => {
    if (request.method() === "POST" && request.url().endsWith("/api/v1/shelf-inspections")) {
      seen.push(request.postData() ?? "");
    }
  });
  return seen;
}

async function openUpload(page: Page) {
  await page.goto("/");
  await page.getByLabel("Image source").selectOption("upload");
}

async function grant(page: Page) {
  await permission(page).check();
  await alignment(page).check();
}

for (const width of [1280, 320]) {
  test(`replacing and removing photos resets consent, alignment and corners at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 820 });
    await openUpload(page);
    await expect(permission(page)).toBeDisabled();

    await beforeInput(page).setInputFiles(BEFORE);
    await page.getByLabel("Top left X").fill("84");
    await grant(page);
    await beforeInput(page).setInputFiles(AFTER);
    await expect(permission(page)).not.toBeChecked();
    await expect(alignment(page)).not.toBeChecked();
    await expect(page.getByLabel("Top left X")).toHaveValue("0");
    await expect(run(page)).toBeDisabled();

    await grant(page);
    await afterInput(page).setInputFiles(AFTER);
    await expect(permission(page)).not.toBeChecked();
    await grant(page);
    await page.getByRole("button", { name: "Remove after photo" }).focus();
    await page.keyboard.press("Enter");
    await expect(afterInput(page)).toBeFocused();
    expect(await chosen(afterInput(page))).toBe(0);
    await expect(preview(page, "After photo")).toHaveCount(0);
    await expect(permission(page)).not.toBeChecked();

    await grant(page);
    await page.getByRole("button", { name: "Remove before photo" }).click();
    await expect(preview(page, "Before photo")).toHaveCount(0);
    await expect(page.getByRole("group", { name: /Shelf corners/ })).toHaveCount(0);
    expect(await chosen(beforeInput(page))).toBe(0);
    await expect(permission(page)).toBeDisabled();
    await expect(permission(page)).not.toBeChecked();
    await expect(run(page)).toBeDisabled();
    expect(await overflow(page)).toBeLessThanOrEqual(0);
    const scan = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
    expect(scan.violations).toEqual([]);
  });
}

test("after each success the form is empty and the same photo can be chosen again", async ({ page }) => {
  const sent = submissions(page);
  await openUpload(page);
  const identifiers: string[] = [];
  for (let attempt = 0; attempt < 2; attempt += 1) {
    await beforeInput(page).setInputFiles(BEFORE);
    await expect(preview(page, "Before photo")).toBeVisible();
    await grant(page);
    await run(page).dblclick();
    // An empty native input is what lets the browser report the same file as a new choice.
    await expect.poll(() => chosen(beforeInput(page))).toBe(0);
    await expect(preview(page, "Before photo")).toHaveCount(0);
    await expect(page.getByRole("group", { name: /Shelf corners/ })).toHaveCount(0);
    await expect(permission(page)).not.toBeChecked();
    await expect(heading(page)).toBeVisible();
    identifiers.push(new URL(page.url()).searchParams.get("inspection") ?? "");
  }
  expect(sent).toHaveLength(2);
  expect(new Set(identifiers).size).toBe(2);
  await beforeInput(page).setInputFiles(BEFORE);
  await expect(preview(page, "Before photo")).toBeVisible();
});

test("switching source discards the selection and a busy server keeps it", async ({ page }) => {
  let refuse = true;
  await page.route("**/api/v1/shelf-inspections", async (route) => {
    if (route.request().method() !== "POST" || !refuse) return route.fallback();
    refuse = false;
    return route.fulfill({ status: 429, contentType: "application/json", body: '{"code":"inspection-busy"}' });
  });
  await openUpload(page);
  await beforeInput(page).setInputFiles(BEFORE);
  await grant(page);
  await page.getByLabel("Image source").selectOption("glare");
  await page.getByLabel("Image source").selectOption("upload");
  await expect(preview(page, "Before photo")).toHaveCount(0);
  expect(await chosen(beforeInput(page))).toBe(0);
  await expect(permission(page)).not.toBeChecked();

  await beforeInput(page).setInputFiles(BEFORE);
  await page.getByLabel("Top left X").fill("84");
  await grant(page);
  await run(page).click();
  await expect(page.getByRole("alert")).toContainText("Another inspection is running");
  await expect(preview(page, "Before photo")).toBeVisible();
  await expect(page.getByLabel("Top left X")).toHaveValue("84");
  await expect(permission(page)).toBeChecked();
  expect(await chosen(beforeInput(page))).toBe(1);
  await run(page).click();
  await expect(heading(page)).toBeVisible();
  await expect(page.getByRole("alert")).toHaveCount(0);
});

for (const width of [1280, 320]) {
  test(`a failed first catalog request can be retried by keyboard at ${width}px`, async ({ page }) => {
    const sent = submissions(page);
    await page.setViewportSize({ width, height: 820 });
    await page.route(CATALOG, (route) => route.fulfill({ status: 503, body: "" }), { times: 1 });
    await page.goto("/");
    const retry = page.getByRole("button", { name: "Retry loading shelf options" });
    await expect(page.getByRole("alert")).toContainText("Shelf options could not be loaded");
    await expect(page.getByLabel("Image source")).toHaveCount(0);
    await expect(page.getByRole("contentinfo")).not.toContainText("24 hours");
    expect(await overflow(page)).toBeLessThanOrEqual(0);
    await retry.focus();
    await page.keyboard.press("Enter");
    await expect(page.getByLabel("Image source")).toBeFocused();
    await expect(page.getByRole("contentinfo")).toContainText("Previews expire after 24 hours");
    await expect(page.getByRole("contentinfo")).toContainText("30 days");
    await expect(page.getByRole("alert")).toHaveCount(0);
    expect(sent).toEqual([]);
  });
}

test("a catalog outage leaves saved inspections in place and submits nothing", async ({ page }) => {
  await page.goto("/");
  await run(page).click();
  await expect(heading(page)).toBeVisible();
  const saved = page.url();
  const sent = submissions(page);
  await page.route(CATALOG, (route) => route.fulfill({ status: 503, body: "" }), { times: 1 });
  await page.reload();
  await expect(page.getByRole("button", { name: "Retry loading shelf options" })).toBeVisible();
  await expect(heading(page)).toBeVisible();
  await expect(page.getByText("Saved inspections", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Retry loading shelf options" }).click();
  await expect(page.getByLabel("Image source")).toBeVisible();
  await expect(heading(page)).toBeVisible();
  expect(page.url()).toBe(saved);
  expect(sent).toEqual([]);
});

test("opening another saved inspection leaves the catalog request recoverable", async ({ page }) => {
  await page.goto("/");
  await run(page).click();
  await expect(heading(page)).toBeVisible();
  await expect(run(page)).toBeEnabled();
  const first = new URL(page.url()).searchParams.get("inspection");
  if (!first) throw new Error("Expected the first saved inspection ID");
  await run(page).click();
  await expect(page).not.toHaveURL(new RegExp(first));
  await expect(run(page)).toBeEnabled();

  let releaseCatalog!: () => void;
  const heldCatalog = new Promise<void>((resolve) => { releaseCatalog = resolve; });
  await page.route(CATALOG, async (route) => {
    await heldCatalog;
    await route.fulfill({ status: 503, body: "" });
  }, { times: 1 });

  const sent = submissions(page);
  try {
    await page.reload();
    await expect(heading(page)).toBeVisible();
    await page.getByText("Saved inspections", { exact: true }).click();
    await page.getByRole("button", { name: new RegExp(first.slice(0, 6)) }).press("Enter");
    await expect(page).toHaveURL(new RegExp(first));
    await expect(heading(page)).toBeVisible();
  } finally {
    releaseCatalog();
  }

  const retry = page.getByRole("button", { name: "Retry loading shelf options" });
  await expect(retry).toBeVisible();
  await retry.press("Enter");
  await expect(page.getByLabel("Image source")).toBeFocused();
  await expect(page).toHaveURL(new RegExp(first));
  await expect(heading(page)).toBeVisible();
  expect(sent).toEqual([]);
});
