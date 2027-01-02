import type { Page } from "@playwright/test";
import { expect, expectAccessible, openForm, test } from "./fixtures";

const panelOf = (page: Page) => page.getByRole("region", { name: "Listing details" });

test("details open at their own address and close back to where you were", async ({ page, isMobile }) => {
  await page.goto("/search/sample-rent");
  const photo = page.getByRole("list", { name: "Homes" }).getByRole("button", { name: /^2\. / });
  const link = page.getByRole("link", { name: "See details" });
  if (isMobile) await photo.click();
  else {
    await page.getByRole("button", { name: /^Number 2,/ }).click();
    await link.click();
  }
  await expect(page).toHaveURL(/\/listing\//);
  const panel = panelOf(page);
  await expect(panel.getByRole("heading", { level: 2 })).toBeFocused();
  await expect(panel.getByText(/^Meets \d of \d things you asked for$/)).toBeVisible();
  await expect(panel.getByText("Listed by Sample Brokerage")).toBeVisible();
  await expectAccessible(page);
  await page.keyboard.press("Escape");
  await expect(page).toHaveURL(/sample-rent$/);
  await expect(panel).toBeHidden();
  await expect(isMobile ? photo : link).toBeFocused();
});

test("an unknown home says so and keeps the results", async ({ page }) => {
  await page.goto("/search/sample-rent/listing/nope");
  await expect(page.getByText("That home is not in these results.")).toBeVisible();
  await page.getByRole("button", { name: "Close details" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("12 homes for rent");
  await expect(page).toHaveURL(/sample-rent$/);
});

test("a link to a home in a search not run yet says so, and can be closed", async ({ page }) => {
  await page.goto("/search/sample-new/listing/nope");
  await expect(page.getByText("That home is not in these results.")).toBeVisible();
  await page.getByRole("button", { name: "Close details" }).click();
  await openForm(page);
  await expect(page.getByRole("button", { name: /^Where/ })).toBeVisible();
});

test("the browser's Back button closes them, and a shared link opens them", async ({ page }) => {
  await page.goto("/search/sample-rent");
  await page.getByRole("radio", { name: "Scorecard" }).click();
  await page.getByRole("button", { name: /Cambie St/ }).first().click();
  await expect(panelOf(page).getByRole("heading", { level: 2 })).toContainText("Cambie St");
  const url = page.url();
  await page.goBack();
  await expect(panelOf(page)).toBeHidden();
  await page.goto(url);
  await expect(panelOf(page).getByRole("heading", { level: 2 })).toContainText("Cambie St");
});

test("in the Scorecard a row opens details, and another row changes them", async ({ page, isMobile }) => {
  test.skip(isMobile);
  await page.goto("/search/sample-rent");
  await page.getByRole("radio", { name: "Scorecard" }).click();
  await page.getByRole("row", { name: /Cambie St/ }).getByRole("cell").nth(2).click();
  const heading = panelOf(page).getByRole("heading", { level: 2 });
  await expect(heading).toContainText("Cambie St");
  await expect(page.getByRole("region", { name: "Map" })).toBeHidden();
  await page.getByRole("row", { name: /W 4th/ }).getByRole("cell").nth(2).click();
  await expect(heading).toContainText("W 4th");
  await page.goBack(); // one step closes, however many homes were looked at
  await expect(panelOf(page)).toBeHidden();
  await expect(page.getByRole("row", { name: /W 4th/ })).toHaveAttribute("aria-current", "true");
});

test("a home that stays open gets a summary and the way there", async ({ page }) => {
  await page.goto("/search/sample-rent");
  await page.getByRole("radio", { name: "Scorecard" }).click();
  await page.getByRole("button", { name: /Victoria Dr/ }).first().click();
  const panel = panelOf(page);
  await expect(panel.getByText(/^A sample summary/)).toBeVisible({ timeout: 8000 });
  await expect(panel.getByText("Leaving now: 5 min walk, 14 min Expo Line, 3 min walk.")).toBeVisible();
  await expectAccessible(page);
});
