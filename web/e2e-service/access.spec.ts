import { chromium, test as base } from "@playwright/test";
import { db, expect, expectAccessible, heading, homes, search, signIn, someone, test } from "./fixtures";

base("someone not invited asks, and can search once they are let in", async ({ page }) => {
  const email = someone("elsewhere.org");
  await page.goto("/search/abc");
  await page.waitForURL("**/?next=%2Fsearch%2Fabc");
  await expect(page.getByRole("heading", { name: "Find a home that fits your day" })).toBeVisible();
  await page.getByLabel("Email").waitFor();
  await expectAccessible(page);
  await signIn(page, email);
  await expect(heading(page)).toHaveText("You need an invite");
  await expectAccessible(page);
  await page.getByRole("button", { name: "Request access" }).click();
  await expect(heading(page)).toHaveText("Your request is in");
  await expectAccessible(page);
  db("invite", email);
  await page.reload();
  await expect(page.getByText("Your searches will appear here.")).toBeVisible();
  await expectAccessible(page);
});

test("recent searches lead back to each search, and nobody else's can be opened", async ({ page, browser }) => {
  await search(page);
  await expect(heading(page)).toHaveText(/homes for rent$/, { timeout: 20_000 });
  const address = page.url();
  await page.getByRole("link", { name: "Home search" }).click();
  const row = page.getByRole("link", { name: /^Rent in Vancouver, 2\+ bedrooms \d+ homes / });
  await expect(row).toBeVisible();
  await expect(page.getByText("Sample homes")).toHaveCount(0);
  await expectAccessible(page);
  await row.click();
  await expect(page).toHaveURL(address);

  const stranger = await (await browser.newContext()).newPage();
  await signIn(stranger, someone());
  await stranger.goto(address);
  await expect(stranger.getByText("We can't find that search.")).toBeVisible();
  await stranger.context().close();
});

test("after signing out, Back shows no homes", async ({ baseURL, isMobile }) => {
  base.skip(isMobile, "the same in both sizes");
  // Playwright turns off the copies Chrome keeps for Back. People have them.
  const browser = await chromium.launch({ channel: "chrome", ignoreDefaultArgs: ["--disable-back-forward-cache"] });
  const page = await browser.newPage({ baseURL });
  await signIn(page, someone());
  await page.getByRole("button", { name: "New search" }).click();
  await page.getByText("Choose a city and the number").waitFor();
  await search(page);
  await expect(homes(page).first()).toBeVisible({ timeout: 20_000 });
  await page.getByRole("button", { name: "Account" }).click();
  await page.getByRole("button", { name: "Sign out" }).click();
  await page.waitForURL(`${baseURL}/`);
  await page.getByLabel("Email").waitFor();
  await page.goBack({ waitUntil: "commit" });
  await expect(page.getByLabel("Email")).toBeVisible();
  await expect(homes(page)).toHaveCount(0);
  await browser.close();
});
