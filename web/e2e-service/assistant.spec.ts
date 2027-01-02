import { assistant, closeAssistant, db, expect, expectAccessible, heading, homes, log, openForm, say, test } from "./fixtures";

const SLOW = { timeout: 20_000 };
const FIRST = "Find 2 bedroom homes in Vancouver up to $2,900";

test("a search made in words fills the form, and a change in words changes it", async ({ page, email }) => {
  await say(page, FIRST);
  await expect(assistant(page).getByText("Searching for listings").first()).toBeVisible(SLOW);
  await expect(log(page)).toContainText(/\d+ homes fit/, SLOW);
  await expect(log(page)).toContainText("Search changed. Cities: Vancouver. Rent up to $2,900.");
  await expectAccessible(page);
  await say(page, "up to $2,500");
  await expect(log(page)).toContainText("Rent up to $2,500.", SLOW);
  await closeAssistant(page);
  await expect(homes(page).first()).toContainText("1. $");
  await expect(heading(page)).toHaveText(/homes? for rent$/);
  await openForm(page);
  await expect(page.getByLabel("Rent up to")).toHaveValue("2,500");
  await expect(page.getByRole("button", { name: /^Where/ })).toHaveAccessibleName(/Vancouver/);
  expect(db("spent", email)).toBe("1"); // the cheaper ones were among those already found
  expect(db("spent", email, "chat_message")).toBe("2");
});

test("a question can be answered after a reload", async ({ page }) => {
  await say(page, "Help me choose a city");
  await expect(page.getByRole("group", { name: "Where would you like to live?" })).toBeVisible(SLOW);
  await page.reload();
  await page.getByRole("button", { name: "Assistant has a question" }).filter({ visible: true }).click();
  await page.getByRole("checkbox", { name: "Burnaby" }).click();
  await page.getByRole("button", { name: "Send answer" }).click();
  await expect(log(page)).toContainText("You answered: Burnaby", SLOW);
  await expect(log(page)).toContainText(/\d+ homes fit/, SLOW);
});

test("a reload while the assistant writes goes on where it was", async ({ page }) => {
  await say(page, "Tell me a story");
  await expect(assistant(page).getByText(/This is a long sample answer/)).toBeVisible(SLOW);
  await page.reload();
  await page.getByRole("button", { name: "Assistant is working" }).filter({ visible: true }).click();
  await expect(assistant(page).getByText("Tell me a story")).toBeVisible();
  await expect(log(page)).toContainText("This is a long sample answer.", SLOW);
  await expect(assistant(page).getByText("Tell me a story")).toHaveCount(1);
});

test("an answer can be stopped, and the message comes back", async ({ page }) => {
  await say(page, "Tell me a story");
  await expect(assistant(page).getByText(/This is a long sample answer/)).toBeVisible(SLOW);
  await assistant(page).getByRole("button", { name: "Stop" }).click();
  await expect(assistant(page).getByRole("alert")).toHaveText("Stopped.", SLOW);
  await expect(page.getByRole("textbox", { name: "Message" })).toHaveValue("Tell me a story");
});

test("when the model is down the message comes back, also after a reload", async ({ page }) => {
  await say(page, "Pretend to be down");
  await expect(assistant(page).getByRole("alert")).toContainText("The assistant could not answer.", SLOW);
  await page.reload();
  await page.getByRole("button", { name: /^Assistant/ }).filter({ visible: true }).click();
  await expect(page.getByRole("textbox", { name: "Message" })).toHaveValue("Pretend to be down");
});

test("the day's messages run out, and the form still works", async ({ page, email }) => {
  db("spend", email, "100", "chat_message");
  await say(page, FIRST);
  await expect(assistant(page).getByRole("alert")).toContainText("You have sent as many messages as today allows.");
  await expect(page.getByRole("textbox", { name: "Message" })).toHaveValue(FIRST);
});

test("what the form cannot say is told above the homes, and searching again undoes it", async ({ page }) => {
  await say(page, FIRST);
  await expect(log(page)).toContainText(/\d+ homes fit/, SLOW);
  await say(page, "Show only apartments");
  await closeAssistant(page);
  const narrowed = page.getByText(/^Narrowed by the assistant: apartment/);
  await expect(narrowed).toBeVisible(SLOW);
  await page.getByRole("button", { name: "Update or download" }).click();
  await page.getByRole("button", { name: "Search again" }).click();
  await expect(narrowed).toHaveCount(0, SLOW);
});
