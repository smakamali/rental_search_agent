import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import criteriaJson from "@/sample/criteria.json";
import { renderWithService, type Routes, stubService } from "@/testing/service";
import { AccountPage } from "./account-page";

const ACCOUNT = {
  email: "ann@example.com",
  name: "Ann",
  defaults: criteriaJson.rent,
  usage: [
    { kind: "city_search", used: 3, limit: 20 },
    { kind: "chat_message", used: 0, limit: 50 },
  ],
};
let routes: Routes;
let asked: ReturnType<typeof stubService>;
beforeEach(() => {
  routes = { "GET /api/account": [200, ACCOUNT], "DELETE /api/account/defaults": [204], "DELETE /api/account": [204] };
  asked = stubService(routes);
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});
const press = (name: string) => userEvent.click(screen.getByRole("button", { name }));

test("shows who you are, what new searches start with, and today's use", async () => {
  renderWithService(<AccountPage />);
  expect(await screen.findByText("ann@example.com")).toBeVisible();
  expect(screen.getByText("Rent in Vancouver, Burnaby, up to $2,900, 2+ bedrooms")).toBeVisible();
  const use = within(screen.getByRole("region", { name: "Used today" }));
  expect(use.getByText("City searches").parentElement).toHaveTextContent("3 of 20");
  expect(use.getByText("Messages to the assistant").parentElement).toHaveTextContent("0 of 50");
});

test("defaults can be cleared", async () => {
  renderWithService(<AccountPage />);
  await screen.findByText("ann@example.com");
  routes["GET /api/account"] = [200, { ...ACCOUNT, defaults: null }];
  await press("Clear defaults");
  expect(await screen.findByText(/^None yet/)).toBeVisible();
  expect(asked.map((ask) => ask.route)).toContain("DELETE /api/account/defaults");
});

test("deleting the account says what goes and what stays, and asks first", async () => {
  const assign = vi.spyOn(window.location, "assign").mockImplementation(() => {});
  const { queries } = renderWithService(<AccountPage />);
  await screen.findByText("ann@example.com");
  await press("Delete account");
  expect(asked.map((ask) => ask.route)).not.toContain("DELETE /api/account");
  expect(screen.getByText(/searches, homes, conversations and defaults/)).toHaveTextContent("Your invite stays");
  await press("Delete everything");
  await waitFor(() => expect(assign).toHaveBeenCalledWith("/"));
  expect(queries.getQueryCache().getAll()).toEqual([]);
});

test("a deletion that fails says so and leaves everything", async () => {
  routes["DELETE /api/account"] = "down";
  renderWithService(<AccountPage />);
  await screen.findByText("ann@example.com");
  await press("Delete account");
  await press("Delete everything");
  expect(await screen.findByRole("alert")).toHaveTextContent("That did not work. Nothing was deleted. Try again.");
});

test("the service being down can be tried again", async () => {
  routes["GET /api/account"] = "down";
  renderWithService(<AccountPage />);
  const again = await screen.findByRole("button", { name: "Try again" });
  routes["GET /api/account"] = [200, ACCOUNT];
  await userEvent.click(again);
  expect(await screen.findByText("ann@example.com")).toBeVisible();
});
