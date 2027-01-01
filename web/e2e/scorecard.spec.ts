import { expect, expectAccessible, pinLabels, test } from "./fixtures";

test("switching keeps the sort, selection and labels, and never searches", async ({ page }) => {
  await page.goto("/search/sample-rent");
  await pinLabels(page).getByRole("radio", { name: "Match score" }).click();
  await page.getByRole("button", { name: /^Number 4,/ }).click();
  await page.getByRole("combobox", { name: "Sort by" }).click();
  await page.getByRole("option", { name: "Lowest rent" }).click();
  await page.getByRole("radio", { name: "Scorecard" }).click();
  await expect(page.getByRole("combobox", { name: "Sort by" })).toContainText("Lowest rent");
  await expect(page.getByRole("progressbar")).toHaveCount(0);
  await page.getByRole("radio", { name: "Map", exact: true }).click();
  await expect(page.getByRole("button", { name: /^Number 4,/ })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("button", { name: /^Number 4,/ })).toHaveText(/%$/);
});

test("the chosen view is the one that opens next time", async ({ page }) => {
  await page.goto("/search/sample-rent");
  await page.getByRole("radio", { name: "Scorecard" }).click();
  await page.goto("/search/sample-buy");
  await expect(page.getByRole("radio", { name: "Scorecard" })).toBeChecked();
  await expectAccessible(page);
});

test("the table has the columns that were asked for", async ({ page, isMobile }) => {
  test.skip(isMobile);
  await page.goto("/search/sample-rent");
  await page.getByRole("radio", { name: "Scorecard" }).click();
  await expect(page.getByRole("columnheader")).toHaveText(["Home", "Match", "Rent", "Bedrooms", "Transit to Waterfront Station", "Parking", "Balcony", "Pet-friendly", "Facing", "Size"]);
  await page.getByRole("row").nth(3).hover();
  await expect(page.locator("[data-hot=true]")).toHaveCount(1);
  await expect(page.locator("[data-hot=true]")).toHaveAccessibleName(/^Number 3,/);
  await expect(page.getByRole("row", { name: /W 4th at Balsam/ })).toContainText("Over your limit");
});

test("the Home column stays put while the rest scrolls sideways", async ({ page, isMobile }) => {
  test.skip(isMobile);
  await page.setViewportSize({ width: 1000, height: 800 });
  await page.goto("/search/sample-rent");
  await page.getByRole("radio", { name: "Scorecard" }).click();
  const home = page.getByRole("rowheader").first();
  const before = (await home.boundingBox())!.x;
  const table = page.getByRole("region", { name: "Homes compared" });
  expect(await table.evaluate((el) => el.scrollWidth > el.clientWidth)).toBe(true);
  await table.evaluate((el) => (el.scrollLeft = 300));
  expect((await home.boundingBox())!.x).toBe(before);
});

test("on a phone each home is a block with every criterion", async ({ page, isMobile }) => {
  test.skip(!isMobile);
  await page.goto("/search/sample-rent");
  await page.getByRole("radio", { name: "Scorecard" }).click();
  const block = page.getByRole("article").first();
  for (const name of ["Transit to Waterfront Station", "Balcony", "Pet-friendly", "Facing", "Size"]) await expect(block.getByText(name)).toBeVisible();
  await expect(page.getByRole("region", { name: "Map" })).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});
