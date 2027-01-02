import type { Page } from "@playwright/test";
import { db, expect, heading, search, test } from "./fixtures";

const SLOW = { timeout: 20_000 };
const panel = (page: Page) => page.getByRole("region", { name: "Listing details" });
const summary = (page: Page) => panel(page).getByText(/^A sample summary/);

test("a summary is written once, and the first trip is told step by step", async ({ page, email }) => {
  await search(page, { trips: "40 min by transit to Waterfront Station" });
  await expect(heading(page)).toHaveText(/homes for rent$/, SLOW);
  await page.getByRole("radio", { name: "Scorecard" }).filter({ visible: true }).click();
  const first = page.getByRole("button", { name: /Victoria Dr/ }).first();
  await first.click();
  await expect(summary(page)).toBeVisible(SLOW);
  await expect(panel(page).getByText("Leaving now: 5 min walk, 14 min Expo Line, 3 min walk.")).toBeVisible(SLOW);
  await page.reload();
  await expect(summary(page)).toBeVisible(SLOW);
  expect(db("spent", email, "summary")).toBe("1");
});

test("when the day's summaries are used, the facts are still there", async ({ page, email }) => {
  db("spend", email, "30", "summary");
  await search(page);
  await expect(heading(page)).toHaveText(/homes for rent$/, SLOW);
  await page.getByRole("radio", { name: "Scorecard" }).filter({ visible: true }).click();
  await page.getByRole("button", { name: /Victoria Dr/ }).first().click();
  await expect(panel(page).getByText("You have used today's summaries. You can read new ones tomorrow.")).toBeVisible(SLOW);
  await expect(panel(page).getByRole("heading", { name: "From the listing" })).toBeVisible();
});
