import { expect, heading, homes, search, test } from "./fixtures";

test("the homes come after the connection was gone when the search finished", async ({ page, context }) => {
  await search(page);
  await expect(page.getByText("Searching listings")).toBeVisible();
  await context.setOffline(true);
  await expect(page.getByText("Reconnecting")).toBeVisible({ timeout: 15_000 });
  await context.setOffline(false);
  await expect(heading(page)).toHaveText(/homes for rent$/, { timeout: 20_000 });
  await expect(homes(page).first()).toBeVisible();
  await expect(page.getByRole("progressbar")).toHaveCount(0);
});

test("signing out in another tab ends the next search at the sign-in page", async ({ page, context }) => {
  await search(page);
  await expect(heading(page)).toHaveText(/homes for rent$/, { timeout: 20_000 });
  const other = await context.newPage();
  await other.goto("/search");
  await other.getByRole("button", { name: "Account" }).click();
  await other.getByRole("button", { name: "Sign out" }).click();
  await other.getByLabel("Email").waitFor();
  const posted = page.waitForResponse((response) => response.request().method() === "POST" && response.status() === 401);
  await search(page, { cities: ["Burnaby, BC"] });
  await posted;
  await expect(page.getByLabel("Email")).toBeVisible();
  await expect(page).toHaveURL(/\?next=%2Fsearch%2F/);
  await expect(homes(page)).toHaveCount(0);
});
