import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { type SearchClient, SearchClientContext } from "@/api/client";
import type { SearchView } from "@/api/types";
import { ann, stubService } from "@/testing/service";
import { aView } from "@/testing/view";
import { Workspace } from "./workspace";

vi.mock("next/navigation", () => ({ useParams: () => ({}), useRouter: () => ({ push: () => {}, replace: () => {} }) }));
vi.mock("@/lib/use-is-laptop", () => ({ useIsLaptop: () => true }));

const empty = aView({ homes: null, can_rerank: false });
const get = vi.fn<SearchClient["get"]>();

function open(more: Partial<SearchClient> = {}) {
  const queries = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const client = { get, regions: async () => [], account: null, exportUrl: () => null, ...more } as Partial<SearchClient> as SearchClient;
  render(
    <QueryClientProvider client={queries}>
      <SearchClientContext value={client}>
        <Workspace id="s1" view="scorecard" pinLabel="rank" />
      </SearchClientContext>
    </QueryClientProvider>,
  );
  return { show: (view: SearchView) => queries.setQueryData(["search", "s1"], view) };
}

beforeEach(() => {
  document.cookie = "hs_view=; path=/; max-age=0";
  stubService({ "GET /api/me": [200, ann] });
  vi.spyOn(console, "error").mockImplementation(() => {});
});
afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

const budget = () => screen.findByRole("textbox", { name: /^Rent up to/ });

test("a search that does not load can be tried again", async () => {
  get.mockRejectedValueOnce(new Error("offline")).mockResolvedValueOnce(empty);
  open();
  await userEvent.click(await screen.findByRole("button", { name: "Try again" }));
  expect(await budget()).toHaveValue("2,900");
});

test("the form shows what was asked for last, even if it found nothing", async () => {
  get.mockResolvedValue({ ...empty, asked: { ...empty.criteria, budget_max: 2345 } });
  open();
  expect(await budget()).toHaveValue("2,345");
});

test("a newer copy fills the form unless the form was changed", async () => {
  get.mockResolvedValue(empty);
  const { show } = open();
  const newer = (budget_max: number) => ({ ...empty, criteria: { ...empty.criteria, budget_max } });
  await budget();
  show(newer(2500));
  await waitFor(async () => expect(await budget()).toHaveValue("2,500"));
  await userEvent.clear(await budget());
  await userEvent.type(await budget(), "2100");
  show(newer(2700));
  await new Promise((done) => setTimeout(done, 50));
  expect(await budget()).toHaveValue("2100");
});

// --- The assistant --------------------------------------------------------

const openAssistant = async () => userEvent.click(await screen.findByRole("button", { name: /^Assistant/ }));
const box = () => screen.getByRole("textbox", { name: "Message" });

test("what was typed for the assistant survives closing it and changing the view", async () => {
  get.mockResolvedValue(aView());
  open();
  await openAssistant();
  await userEvent.type(box(), "Only condos");
  await userEvent.click(screen.getByRole("button", { name: "Close assistant" }));
  await waitFor(() => expect(screen.getByRole("button", { name: /^Assistant/ })).toHaveFocus());
  await userEvent.click(screen.getAllByRole("radio", { name: "Map" })[0]); // one for each size of screen
  await openAssistant();
  expect(box()).toHaveValue("Only condos");
});

test("a message that got no answer is back in the box, unless something else was typed", async () => {
  get.mockResolvedValue(aView({ unsent: "Cheaper" }));
  const { show } = open();
  await openAssistant();
  expect(box()).toHaveValue("Cheaper");
  await userEvent.clear(box());
  await userEvent.type(box(), "Bigger");
  show(aView({ unsent: "Older" }));
  await new Promise((done) => setTimeout(done, 30));
  expect(box()).toHaveValue("Bigger");
});

test("a waiting question and what the assistant narrowed are told without opening it", async () => {
  const question = { id: "q", kind: "question" as const, text: "Which?", choices: ["A"], multiple: false, answer: null };
  get.mockResolvedValue(aView({ conversation: [question], narrowed: ["Townhouses only", "At least $1,000"] }));
  open();
  expect(await screen.findByRole("button", { name: "Assistant has a question" })).toBeVisible();
  expect(screen.getByText("Narrowed by the assistant: townhouses only, At least $1,000.")).toBeVisible();
});

test("a search that was only talked about can be saved and deleted", async () => {
  const said = { id: "1", kind: "user" as const, text: "I work at 12 Main St", choices: [], multiple: false, answer: null };
  const untouched = { ...empty, criteria: blank, searched_at: null };
  get.mockResolvedValue(untouched);
  const { show } = open();
  await budget();
  expect(screen.queryByRole("button", { name: "Save search" })).toBeNull();
  show({ ...untouched, version: 2, conversation: [said] });
  expect(await screen.findByRole("button", { name: "Save search" })).toBeVisible();
});

// --- Defaults -------------------------------------------------------------

const blank = { ...empty.criteria, cities: [], budget_max: null, min_bedrooms: null };
const defaults = { ...empty.criteria, budget_max: 2100 };

test("a new search starts from the defaults, and Buy brings its own budget", async () => {
  get.mockResolvedValue({ ...empty, criteria: blank, searched_at: null, defaults, budgets: { for_rent: 2100, for_sale: 800000 } });
  open();
  expect(await budget()).toHaveValue("2,100");
  expect(screen.getByText("Your defaults are filled in.")).toBeVisible();
  await userEvent.click(screen.getByRole("radio", { name: "Buy" }));
  expect(screen.getByRole("textbox", { name: /^Price up to/ })).toHaveValue("800,000");
});

test("a search that was run keeps what it was run with", async () => {
  get.mockResolvedValue(aView({ defaults, budgets: { for_rent: 2100, for_sale: null } }));
  open();
  expect(await budget()).toHaveValue("2,900");
});

test("the form can be saved as the defaults, once", async () => {
  get.mockResolvedValue(aView());
  const saveDefaults = vi.fn().mockResolvedValue(undefined);
  open({ account: { saveDefaults, rememberLook: vi.fn() } });
  await userEvent.click(await screen.findByRole("button", { name: /^More \d/ }));
  await userEvent.click(screen.getByRole("button", { name: "Save as my defaults" }));
  expect(saveDefaults).toHaveBeenCalledWith(empty.criteria);
  expect(await screen.findByText("New searches start with this.")).toBeVisible();
  expect(screen.queryByRole("button", { name: "Save as my defaults" })).toBeNull();
});

test("the chosen view is remembered for other devices too", async () => {
  get.mockResolvedValue(aView());
  const rememberLook = vi.fn().mockResolvedValue(undefined);
  open({ account: { saveDefaults: vi.fn(), rememberLook } });
  await userEvent.click((await screen.findAllByRole("radio", { name: "Map" }))[0]);
  expect(rememberLook).toHaveBeenCalledWith({ view: "map" });
});

test("searching again asks for new listings for what the form says", async () => {
  get.mockResolvedValue(aView());
  const run = vi.fn(async function* () {});
  open({ run, exportUrl: () => null });
  await userEvent.click(await screen.findByRole("button", { name: "Update or download" }));
  await userEvent.click(screen.getByRole("button", { name: "Search again" }));
  await waitFor(() => expect(run).toHaveBeenCalled());
  const [, criteria, action, , fresh] = run.mock.calls[0] as unknown[];
  expect([criteria, action, fresh]).toEqual([empty.criteria, "search", true]);
});
