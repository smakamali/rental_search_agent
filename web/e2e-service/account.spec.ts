import { readFileSync } from "node:fs";
import type { Page } from "@playwright/test";
import { expect, expectAccessible, heading, homes, openForm, search, signIn, test } from "./fixtures";

const SLOW = { timeout: 20_000 };
const toList = (page: Page) => page.getByRole("link", { name: "Home search" }).click();
const toAccount = async (page: Page) => {
  await page.getByRole("button", { name: "Account", exact: true }).click();
  await page.getByRole("link", { name: "Your account" }).click();
  await expect(heading(page)).toHaveText("Your account");
};

test("a search is saved, renamed, opened again and deleted", async ({ page }) => {
  await search(page);
  await expect(heading(page)).toHaveText(/homes for rent$/, SLOW);
  await page.getByRole("button", { name: /^Save/ }).click();
  await page.getByRole("textbox", { name: "Name" }).fill("Near work");
  await page.keyboard.press("Enter");
  await page.getByRole("button", { name: "Saved" }).click();
  await page.getByRole("textbox", { name: "Name" }).fill("Near the office");
  await page.getByRole("button", { name: "Rename" }).click();
  await expect(page).toHaveTitle("Near the office | Home search");
  await toList(page);
  const saved = page.getByRole("region", { name: "Saved searches" });
  await saved.getByRole("link", { name: /^Near the office/ }).click();
  await expect(homes(page).first()).toBeVisible();
  await page.reload();
  await page.getByRole("button", { name: "Saved" }).click();
  await page.getByRole("button", { name: "Delete search" }).click();
  await page.getByRole("button", { name: "Delete", exact: true }).click();
  await expect(page).toHaveURL(/\/search$/);
  await expect(page.getByText("Your searches will appear here.")).toBeVisible();
});

test("the homes on screen are in the file", async ({ page }) => {
  await search(page);
  await expect(heading(page)).toHaveText(/homes for rent$/, SLOW);
  const count = Number.parseInt((await heading(page).textContent())!);
  await page.getByRole("button", { name: "Update or download" }).click();
  const [file] = await Promise.all([page.waitForEvent("download"), page.getByRole("link", { name: "CSV" }).click()]);
  expect(file.suggestedFilename()).toMatch(/\.csv$/);
  const text = readFileSync(await file.path(), "utf8");
  expect(text.match(/, Vancouver,/g)).toHaveLength(count);
});

test("defaults fill the next new search until they are cleared", async ({ page }) => {
  await search(page);
  await expect(heading(page)).toHaveText(/homes for rent$/, SLOW);
  await openForm(page);
  await page.getByLabel("Rent up to").fill("2700");
  await page.getByRole("button", { name: /^More/ }).click();
  await page.getByRole("button", { name: "Save as my defaults" }).click();
  await expect(page.getByText("New searches start with this.")).toBeVisible();
  await page.goto("/search");
  await page.getByRole("button", { name: "New search" }).click();
  await expect(page.getByText("Your defaults are filled in.")).toBeVisible();
  await openForm(page);
  await expect(page.getByLabel("Rent up to")).toHaveValue("2,700");
  await page.goto("/account");
  await expect(page.getByText("Rent in Vancouver, up to $2,700, 2+ bedrooms")).toBeVisible();
  await expect(page.getByText("City searches").locator("..")).toContainText("1 of 30");
  await expectAccessible(page);
  await page.getByRole("button", { name: "Clear defaults" }).click();
  await expect(page.getByText(/^None yet/)).toBeVisible();
});

test("a deleted account is gone, and its owner can start over", async ({ page, email }) => {
  await search(page);
  await expect(heading(page)).toHaveText(/homes for rent$/, SLOW);
  await toAccount(page);
  await page.getByRole("button", { name: "Delete account" }).click();
  await page.getByRole("button", { name: "Delete everything" }).click();
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByLabel("Email")).toBeVisible();
  await signIn(page, email);
  await expect(page.getByText("Your searches will appear here.")).toBeVisible();
});
