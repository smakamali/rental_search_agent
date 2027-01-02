import { expect, expectAccessible, openForm, test } from "./fixtures";

test("a search opens with its count and says the homes are samples", async ({ page }) => {
  await page.goto("/search");
  await page.getByRole("link", { name: "Homes to buy" }).click();
  await expect(page).toHaveURL(/\/search\/sample-buy$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("10 homes for sale");
  // Next.js keeps the page you came from, hidden.
  await expect(page.getByText("Sample homes").filter({ visible: true })).toHaveCount(1);
  await expect(page.getByRole("combobox", { name: "Sort by" })).toContainText("Best match");
});

test("an unknown search says so", async ({ page }) => {
  await page.goto("/search/nope");
  await expect(page.getByText("We can't find that search.")).toBeVisible();
  await expectAccessible(page);
});

test("each situation explains itself", async ({ page }) => {
  for (const [id, text] of [
    ["sample-new", "Choose a city and the number of bedrooms to start."],
    ["sample-empty", "No homes fit all of this."],
    ["sample-partial", "Burnaby could not be searched. Showing Vancouver only."],
  ]) {
    await page.goto(`/search/${id}`);
    await expect(page.getByText(text)).toBeVisible();
    await expectAccessible(page);
  }
});

test("an expired search says what happened and can be searched again", async ({ page }) => {
  await page.goto("/search/sample-expired");
  await expect(page.getByText("These homes were removed after 30 days.")).toBeVisible();
  await expectAccessible(page);
  await openForm(page);
  await page.getByRole("button", { name: "Search 2 cities" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("11 homes for rent", { timeout: 8000 });
});

test("the tab is named after the search", async ({ page }) => {
  await page.goto("/search");
  await expect(page).toHaveTitle("Your searches | Home search");
  await page.getByRole("link", { name: "Homes to buy" }).click();
  const title = "Buy in Vancouver, Burnaby, up to $1,000,000, 2+ bedrooms | Home search";
  await expect(page).toHaveTitle(title);
  await page.goto("/search/sample-buy");
  await expect(page).toHaveTitle(title);
  await page.getByRole("link", { name: "Home search" }).click();
  await expect(page).toHaveTitle("Your searches | Home search");
});
