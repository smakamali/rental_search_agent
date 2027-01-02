import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { ann, renderWithService, type Routes, stubService } from "@/testing/service";
import { StartPage } from "./start-page";

const replace = vi.fn();
let address = "";
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace }), useSearchParams: () => new URLSearchParams(address) }));

let routes: Routes;
let asked: ReturnType<typeof stubService>;
beforeEach(() => {
  replace.mockClear();
  address = "";
  routes = { "GET /api/me": [401, { code: "signed_out" }], "GET /api/health": [200, { dev_sign_in: false, google_sign_in: true }] };
  asked = stubService(routes);
});
afterEach(() => vi.unstubAllGlobals());

const google = () => screen.getByRole("link", { name: "Continue with Google" });

test("says what the app is for and keeps the way back", async () => {
  address = "next=/search/s1";
  renderWithService(<StartPage />);
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Find a home that fits your day");
  expect(google()).toHaveAttribute("href", "/api/auth/google?next=%2Fsearch%2Fs1");
  await waitFor(() => expect(asked).toHaveLength(2));
  expect(screen.queryByLabelText("Email")).toBeNull();
  expect(replace).not.toHaveBeenCalled();
});

test.each([
  ["next=/search/s1", "/search/s1"],
  ["", "/search"],
  ["next=https://evil.example", "/search"],
  ["next=//evil.example", "/search"],
  ["next=/searching", "/search"],
  ["next=/account", "/account"],
  ["next=/accounts", "/search"],
])("someone signed in goes on: %s", async (query, to) => {
  address = query;
  routes["GET /api/me"] = [200, ann];
  renderWithService(<StartPage />);
  await waitFor(() => expect(replace).toHaveBeenCalledWith(to));
});

test.each([
  ["sign_in", "Sign-in did not finish. Try again."],
  ["email_unverified", "Google has not verified that email address. Verify it with Google or use another account."],
])("problem %s is explained", (problem, text) => {
  address = `problem=${problem}`;
  renderWithService(<StartPage />);
  expect(screen.getByRole("alert")).toHaveTextContent(text);
});

test("local sign-in is only there when the service allows it", async () => {
  routes["GET /api/health"] = [200, { dev_sign_in: true, google_sign_in: false }];
  routes["POST /api/auth/dev"] = [204];
  renderWithService(<StartPage />);
  await userEvent.type(await screen.findByLabelText("Email"), "ann@example.com");
  expect(screen.queryByRole("link", { name: "Continue with Google" })).toBeNull(); // not set up here
  routes["GET /api/me"] = [200, ann];
  await userEvent.click(screen.getByRole("button", { name: "Local sign-in" }));
  await waitFor(() => expect(replace).toHaveBeenCalledWith("/search"));
  expect(asked).toContainEqual({ route: "POST /api/auth/dev", body: { email: "ann@example.com" } });
});
