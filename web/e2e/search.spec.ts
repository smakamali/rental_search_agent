import type { Page } from "@playwright/test";
import { expect, expectAccessible, openForm, pinLabels, test } from "./fixtures";

const heading = (page: Page) => page.getByRole("heading", { level: 1 });

test("changing to Buy searches again, and earlier homes stay labelled until then", async ({ page }) => {
  await page.goto("/search/sample-rent");
  await openForm(page);
  await page.getByRole("radio", { name: "Buy" }).click();
  await page.getByLabel("Price up to").fill("900000");
  await page.getByRole("button", { name: "Search 2 cities" }).click();
  await expect(page.getByRole("progressbar", { name: "Searching" })).toBeVisible();
  await expect(heading(page)).toHaveText("12 homes for rent");
  await expect(page.getByText("These are your earlier results.")).toBeVisible();
  await expect(heading(page)).toHaveText(/homes for sale$/, { timeout: 8000 });
  await expect(pinLabels(page).getByRole("radio", { name: "Price" })).toBeVisible();
  await expect(page.getByRole("status").filter({ hasText: /^\d+ homes for sale$/ })).toHaveCount(1);
  await expect(page.getByRole("progressbar")).toHaveCount(0);
});

test("a metro opens a city checklist before anything is searched", async ({ page }) => {
  await page.goto("/search/sample-new");
  await openForm(page);
  await page.getByRole("button", { name: /^Where/ }).click();
  await page.getByRole("button", { name: "Metro Vancouver" }).click();
  await expect(page.getByRole("checkbox", { name: "Burnaby" })).toBeChecked();
  await expectAccessible(page);
  await page.getByRole("checkbox", { name: "Burnaby" }).click();
  await expect(page.getByRole("checkbox", { name: "Burnaby" })).not.toBeChecked();
  await expect(page.getByRole("progressbar")).toHaveCount(0);
});

test("a city outside the lists can be typed", async ({ page }) => {
  await page.goto("/search/sample-new");
  await openForm(page);
  const where = page.getByRole("button", { name: /^Where/ });
  await where.click();
  await page.getByLabel("Add a city").fill("Kelowna");
  await page.keyboard.press("Enter");
  await expect(page.getByText("Add the province too, such as Kelowna, BC.")).toBeVisible();
  await page.getByLabel("Add a city").fill("Kelowna, BC");
  await page.keyboard.press("Enter");
  await page.getByLabel("Add a city").fill("toronto");
  await page.keyboard.press("Enter");
  await expect(where).toHaveAccessibleName(/Kelowna, Toronto/);
});

test("wishes only update the ranking", async ({ page }) => {
  await page.goto("/search/sample-rent");
  await openForm(page);
  await page.getByRole("button", { name: "More" }).click();
  await page.getByLabel("Anything else").fill("quiet street");
  await expect(page.getByRole("button", { name: "Update ranking" })).toBeVisible();
  await expectAccessible(page);
});

test("what is missing is said, and its field takes focus", async ({ page }) => {
  await page.goto("/search/sample-new");
  await openForm(page);
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Choose at least one city. Choose the fewest bedrooms you need." })).toBeVisible();
  await expect(page.getByRole("button", { name: /^Where/ })).toBeFocused();
});

test("an amount that cannot be read stops the search", async ({ page }) => {
  await page.goto("/search/sample-rent");
  await openForm(page);
  const rent = page.getByLabel("Rent up to");
  await rent.fill("about two thousand");
  await rent.press("Enter");
  await expect(page.getByRole("alert").filter({ hasText: "Enter an amount, such as 2,900." })).toBeVisible();
  await expect(rent).toBeFocused();
  await expect(rent).toHaveValue("about two thousand");
  await expect(page.getByRole("progressbar")).toHaveCount(0);
});

test("edits made during a search are kept", async ({ page }) => {
  await page.goto("/search/sample-rent");
  await openForm(page);
  await page.getByLabel("Rent up to").fill("2500");
  await page.getByRole("button", { name: "Search 2 cities" }).click();
  await expect(page.getByRole("progressbar")).toBeVisible();
  await openForm(page);
  await page.getByLabel("Rent up to").fill("2450");
  await expect(page.getByRole("button", { name: "Search 2 cities" })).toBeDisabled();
  await expect(page.getByRole("button", { name: "Search 2 cities" })).toBeEnabled({ timeout: 8000 });
  await expect(page.getByLabel("Rent up to")).toHaveValue(/2,?450/);
});

test("a search can be stopped, and the earlier homes stay", async ({ page }) => {
  await page.goto("/search/sample-rent");
  await openForm(page);
  await page.getByLabel("Rent up to").fill("2500");
  await page.getByRole("button", { name: "Search 2 cities" }).click();
  await page.getByRole("button", { name: "Stop" }).click();
  await expect(page.getByText("Stopping. If the search has already started, it still counts.")).toBeVisible();
  await expectAccessible(page);
  await expect(page.getByRole("alert").filter({ hasText: "Search stopped." })).toBeVisible();
  await expect(heading(page)).toHaveText("12 homes for rent");
});

for (const [id, message] of [
  ["sample-down", "We could not reach the listing source. Your earlier homes are still here. Try again in a few minutes."],
  ["sample-limit", "You have used today's searches. You can still sort, switch views and update the ranking."],
]) {
  test(`a failed search keeps the earlier homes and the edits: ${id}`, async ({ page }) => {
    await page.goto(`/search/${id}`);
    await openForm(page);
    await page.getByLabel("Rent up to").fill("2500");
    await page.getByRole("button", { name: /^Search \d/ }).click();
    await expect(page.getByRole("alert").filter({ hasText: message })).toBeVisible(); // Next.js has an alert of its own
    await expect(heading(page)).toHaveText("12 homes for rent");
    await openForm(page);
    await expect(page.getByLabel("Rent up to")).toHaveValue(/2,?500/);
  });
}
