import type { Page } from "@playwright/test";
import { expect, expectAccessible, test } from "./fixtures";

const strip = (page: Page) => page.getByRole("list", { name: "Homes" });

test("a photo, its pin and the card always agree", async ({ page, isMobile }) => {
  await page.goto("/search/sample-rent");
  await page.getByRole("button", { name: /^Number 8,/ }).click();
  const chosen = strip(page).getByRole("button", { name: /^8\. / });
  await expect(chosen).toHaveAttribute("aria-pressed", "true");
  await expect(chosen).toBeInViewport({ ratio: 0.9 });
  if (isMobile) return; // on a phone a tap on a strip photo opens its details
  const card = page.getByRole("region", { name: "Selected home" });
  await expect(card.getByRole("heading")).toHaveText(/^8\. /);
  await strip(page).getByRole("button", { name: /^7\. / }).click();
  await expect(page.getByRole("button", { name: /^Number 7,/ })).toHaveAttribute("aria-pressed", "true");
  await expect(card.getByRole("heading")).toHaveText(/^7\. /);
});

test("sorting reorders the strip without renumbering", async ({ page }) => {
  await page.goto("/search/sample-rent");
  const first = strip(page).getByRole("button").first();
  await expect(first).toHaveAccessibleName(/^1\. /);
  await page.getByRole("combobox", { name: "Sort by" }).click();
  await page.getByRole("option", { name: "Lowest rent" }).click();
  await expect(first).toHaveAccessibleName(/^11\. \$2,350/);
  await expect(strip(page).getByRole("button", { name: /^1\. \$2,650/ })).toHaveCount(1);
});

test("a missing photo has a plain placeholder", async ({ page }) => {
  await page.goto("/search/sample-rent");
  await expect(page.getByText("No photo").filter({ visible: true }).first()).toBeVisible();
  await expectAccessible(page);
});

test("the card never hides a pin", async ({ page, isMobile }) => {
  test.skip(isMobile, "there is no card on a phone");
  await page.goto("/search/sample-rent");
  const card = (await page.getByRole("region", { name: "Selected home" }).boundingBox())!;
  for (const pin of await page.getByRole("button", { name: /^Number \d+,/ }).all()) {
    const box = (await pin.boundingBox())!;
    expect(box.x > card.x + card.width || box.y + box.height < card.y, (await pin.getAttribute("aria-label"))!).toBe(true);
  }
});
