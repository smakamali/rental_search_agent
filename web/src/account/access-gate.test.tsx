import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { ann, renderWithService, type Routes, stubService } from "@/testing/service";
import { AccessGate } from "./access-gate";

const replace = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace }) }));

let routes: Routes;
let asked: ReturnType<typeof stubService>;
beforeEach(() => {
  replace.mockClear();
  routes = { "GET /api/me": [200, ann] };
  asked = stubService(routes);
  window.history.replaceState(null, "", "/search/s1/listing/7?x=1");
});
afterEach(() => vi.unstubAllGlobals());

const open = () => renderWithService(<AccessGate>the page</AccessGate>);

test("invited people see the page", async () => {
  open();
  expect(await screen.findByText("the page")).toBeVisible();
  expect(replace).not.toHaveBeenCalled();
});

test("signed out goes to sign-in, with the way back", async () => {
  routes["GET /api/me"] = [401, { code: "signed_out" }];
  open();
  await waitFor(() => expect(replace).toHaveBeenCalledWith("/?next=%2Fsearch%2Fs1%2Flisting%2F7%3Fx%3D1"));
  expect(screen.queryByText("the page")).toBeNull();
});

test("someone without an invite can ask for one, and sees which email they used", async () => {
  routes["GET /api/me"] = [200, { ...ann, access: "none" }];
  routes["POST /api/access-request"] = [200, { access: "requested" }];
  open();
  expect(await screen.findByRole("heading", { name: "You need an invite" })).toBeVisible();
  expect(screen.getByText(/ann@example\.com/)).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Request access" }));
  expect(await screen.findByRole("heading", { name: "Your request is in" })).toBeVisible();
  expect(screen.queryByText("the page")).toBeNull();
});

test("a request that does not get through says so", async () => {
  routes["GET /api/me"] = [200, { ...ann, access: "none" }];
  routes["POST /api/access-request"] = "down";
  open();
  await userEvent.click(await screen.findByRole("button", { name: "Request access" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("That did not work. Try again.");
});

test.each([
  ["requested", "Your request is in", "You can search once it is approved. Check back here."],
  ["revoked", "Your access has ended", "Ask the person who invited you if this is a mistake."],
])("%s is explained", async (access, title, text) => {
  routes["GET /api/me"] = [200, { ...ann, access }];
  open();
  expect(await screen.findByRole("heading", { name: title })).toBeVisible();
  expect(screen.getByText(text)).toBeVisible();
  expect(screen.getByRole("button", { name: "Sign out" })).toBeVisible();
  expect(screen.queryByRole("button", { name: "Request access" })).toBeNull();
  expect(screen.queryByText("the page")).toBeNull();
});

test("the service being down can be tried again", async () => {
  routes["GET /api/me"] = "down";
  open();
  const again = await screen.findByRole("button", { name: "Try again" });
  routes["GET /api/me"] = [200, ann];
  await userEvent.click(again);
  expect(await screen.findByText("the page")).toBeVisible();
});

test("being signed out while working goes to sign-in", async () => {
  const { queries } = open();
  await screen.findByText("the page");
  routes["GET /api/me"] = [401, { code: "signed_out" }];
  routes["GET /api/searches"] = [401, { code: "signed_out" }];
  const { request } = await import("@/api/request");
  await queries.fetchQuery({ queryKey: ["searches"], queryFn: () => request("/api/searches") }).catch(() => {});
  await waitFor(() => expect(replace).toHaveBeenCalledWith(expect.stringMatching(/^\/\?next=/)));
});

test("signing out forgets everything and starts over", async () => {
  routes["GET /api/me"] = [200, { ...ann, access: "revoked" }];
  routes["POST /api/auth/sign-out"] = [204];
  const assign = vi.spyOn(window.location, "assign").mockImplementation(() => {});
  const { queries } = open();
  await userEvent.click(await screen.findByRole("button", { name: "Sign out" }));
  await waitFor(() => expect(assign).toHaveBeenCalledWith("/"));
  expect(asked.at(-1)!.route).toBe("POST /api/auth/sign-out");
  expect(queries.getQueryCache().getAll()).toEqual([]);
});

test("the account page is open to anyone signed in", async () => {
  routes["GET /api/me"] = [200, { ...ann, access: "revoked" }];
  renderWithService(<AccessGate anyone>the page</AccessGate>);
  expect(await screen.findByText("the page")).toBeVisible();
});

test("someone who may not search can still reach their account", async () => {
  routes["GET /api/me"] = [200, { ...ann, access: "revoked" }];
  open();
  expect(await screen.findByRole("link", { name: "Your account" })).toHaveAttribute("href", "/account");
});
