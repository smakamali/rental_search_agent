import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { type SearchClient, SearchClientContext } from "@/api/client";
import type { SearchView } from "@/api/types";
import { ann, stubService } from "@/testing/service";
import { aView } from "@/testing/view";
import { Workspace } from "./workspace";

vi.mock("next/navigation", () => ({ useParams: () => ({}), useRouter: () => ({}) }));
vi.mock("@/lib/use-is-laptop", () => ({ useIsLaptop: () => true }));

const empty = aView({ homes: null, can_rerank: false });
const get = vi.fn<SearchClient["get"]>();

function open() {
  const queries = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const client = { get, regions: async () => [] } as Partial<SearchClient> as SearchClient;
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
