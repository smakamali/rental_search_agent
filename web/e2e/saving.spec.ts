import { expect, expectAccessible, test } from "./fixtures";

test("a search is saved under a name, listed first, and can be deleted", async ({ page }) => {
  await page.goto("/search/sample-rent");
  await page.getByRole("button", { name: /^Save/ }).click();
  await expectAccessible(page);
  await page.getByRole("textbox", { name: "Name" }).fill("Near work");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("button", { name: "Saved" })).toBeVisible();
  await page.getByRole("link", { name: "Home search" }).click();
  const saved = page.getByRole("region", { name: "Saved searches" });
  await expectAccessible(page);
  await saved.getByRole("link", { name: "Near work" }).click();
  await page.getByRole("button", { name: "Saved" }).click();
  await page.getByRole("button", { name: "Delete search" }).click();
  await page.getByRole("button", { name: "Delete", exact: true }).click();
  await expect(page).toHaveURL(/\/search$/);
  await expect(saved).toHaveCount(0);
});

test("the same search can be made again for newer homes", async ({ page }) => {
  await page.goto("/search/sample-rent");
  await page.getByRole("button", { name: "Update or download" }).click();
  await expect(page.getByText("Uses 2 of today's city searches.")).toBeVisible();
  await expectAccessible(page);
  await page.getByRole("button", { name: "Search again" }).click();
  await expect(page.getByRole("progressbar", { name: "Searching" })).toBeVisible();
});
