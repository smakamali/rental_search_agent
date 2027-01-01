import { expect, pinLabels, test } from "./fixtures";

test("pins change label and are remembered", async ({ page }) => {
  await page.goto("/search/sample-buy");
  const first = page.getByRole("button", { name: /^Number 1,/ });
  await expect(first).toHaveText("1");
  await pinLabels(page).getByRole("radio", { name: "Price" }).click();
  await expect(first).toHaveText(/^\$\d{3}K$|^\$1(\.\d+)?M$/);
  await pinLabels(page).getByRole("radio", { name: "Match score" }).click();
  await expect(first).toHaveText(/^\d+%$/);
  await page.reload();
  await expect(first).toHaveText(/^\d+%$/);
});

test("homes without a location are counted", async ({ page }) => {
  await page.goto("/search/sample-rent");
  await expect(page.getByText("11 of 12 on map")).toBeVisible();
  await expect(pinLabels(page).getByRole("radio", { name: "Rent" })).toBeVisible();
});

test("arrow keys move between pins in rank order", async ({ page }) => {
  await page.goto("/search/sample-rent");
  await page.getByRole("button", { name: /^Number 1,/ }).focus();
  await page.keyboard.press("ArrowRight");
  await expect(page.getByRole("button", { name: /^Number 2,/ })).toBeFocused();
  await page.keyboard.press("ArrowLeft");
  await expect(page.getByRole("button", { name: /^Number 1,/ })).toBeFocused();
});

test("nothing on the map covers a pin", async ({ page }) => {
  await page.goto("/search/sample-rent");
  await expect(page.getByRole("button", { name: /^Number 1,/ })).toBeVisible();
  const covered = await page.getByRole("button", { name: /^Number \d+,/ }).evaluateAll((pins) =>
    pins.flatMap((pin) => {
      const { x, y, width, height } = pin.getBoundingClientRect();
      const top = document.elementFromPoint(x + width / 2, y + height / 2);
      return top && pin.contains(top) ? [] : [pin.getAttribute("aria-label")];
    }),
  );
  expect(covered).toEqual([]);
});
