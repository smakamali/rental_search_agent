import { expect, expectAccessible, test } from "./fixtures";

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
