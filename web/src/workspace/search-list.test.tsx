import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import type { SearchClient } from "@/api/client";
import type { SearchSummary } from "@/api/types";
import { ServiceError } from "@/api/request";
import { ME } from "@/app/queries";
import { ann, renderWithService } from "@/testing/service";
import { aView } from "@/testing/view";
import { NewSearch, SearchList } from "./search-list";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));
beforeEach(() => push.mockClear());

const { criteria } = aView();
const row = (change: Partial<SearchSummary> = {}): SearchSummary => ({
  id: "s1",
  title: null,
  saved: false,
  criteria,
  home_count: 12,
  expired: false,
  updated_at: "2026-12-31T20:00:00Z",
  ...change,
});

test("each search says what it was, what it found and when", async () => {
  const empty = { ...criteria, cities: [] };
  const rows = [
    row(),
    row({ id: "s2", home_count: 1 }),
    row({ id: "s3", home_count: null, expired: true }),
    row({ id: "s4", home_count: null }),
    row({ id: "s5", home_count: null, criteria: empty }),
  ];
  renderWithService(<SearchList />, { list: async () => rows });
  const links = await screen.findAllByRole("link");
  expect(links[0]).toHaveAttribute("href", "/search/s1");
  expect(links[0]).toHaveAccessibleName(/^Rent in Vancouver, Burnaby, up to \$2,900, 2\+ bedrooms 12 homes Dec\.? 31, 2026$/);
  expect(links[1]).toHaveAccessibleName(/ 1 home Dec/);
  expect(links[2]).toHaveAccessibleName(/ Homes removed after 30 days /);
  expect(links[3]).toHaveAccessibleName(/ No homes yet /);
  expect(links[4]).toHaveAccessibleName(/^New search /);
});

test("loading, empty and failed each say so", async () => {
  let answer: (rows: SearchSummary[]) => void = () => {};
  const first = renderWithService(<SearchList />, { list: () => new Promise((done) => (answer = done)) });
  expect(screen.getByRole("status")).toHaveTextContent("Loading your searches");
  answer([]);
  expect(await screen.findByText("Your searches will appear here.")).toBeVisible();
  first.unmount();

  const list = vi.fn<SearchClient["list"]>().mockRejectedValueOnce(new Error("offline")).mockResolvedValueOnce([row()]);
  renderWithService(<SearchList />, { list });
  expect(await screen.findByText("We could not load your searches.")).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByRole("link")).toBeVisible();
});

test("New search opens the new one and ignores a second press", async () => {
  let made: (id: string) => void = () => {};
  const create = vi.fn(() => new Promise<string>((done) => (made = done)));
  renderWithService(<NewSearch />, { create });
  const button = screen.getByRole("button", { name: "New search" });
  await userEvent.dblClick(button);
  made("s9");
  await waitFor(() => expect(push).toHaveBeenCalledWith("/search/s9"));
  await userEvent.click(button);
  expect(create).toHaveBeenCalledTimes(1);
});

test("a new search that could not be made can be tried again", async () => {
  const create = vi.fn<SearchClient["create"]>().mockRejectedValueOnce(new Error("offline")).mockResolvedValueOnce("s9");
  renderWithService(<NewSearch />, { create });
  await userEvent.click(screen.getByRole("button", { name: "New search" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("We could not start a new search. Try again.");
  await userEvent.click(screen.getByRole("button", { name: "New search" }));
  await waitFor(() => expect(push).toHaveBeenCalledWith("/search/s9"));
});

test.each([401, 403])("a new search refused with %i has the app check who is signed in", async (status) => {
  const { queries } = renderWithService(<NewSearch />, { create: async () => Promise.reject(new ServiceError(status, { code: "signed_out" })) });
  queries.setQueryData(ME, ann);
  await userEvent.click(screen.getByRole("button", { name: "New search" }));
  await waitFor(() => expect(queries.getQueryState(ME)?.isInvalidated).toBe(true));
});

test("saved searches come first, under the name they were given", async () => {
  renderWithService(<SearchList />, { list: async () => [row({ id: "s7", title: "Near work", saved: true }), row()] });
  const saved = within(await screen.findByRole("region", { name: "Saved searches" })).getAllByRole("link");
  expect(saved).toHaveLength(1);
  expect(saved[0]).toHaveAccessibleName(/^Near work Rent in Vancouver, .* 12 homes/);
  expect(within(screen.getByRole("region", { name: "Recent searches" })).getAllByRole("link")).toHaveLength(1);
});
