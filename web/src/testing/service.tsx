import { QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { vi } from "vitest";
import { type SearchClient, SearchClientContext } from "@/api/client";
import { makeQueries } from "@/app/queries";

export type Routes = Record<string, [status: number, body?: unknown] | "down">;

/** Answers fetch from `routes`, which a test may change as it goes. Returns what was asked. */
export function stubService(routes: Routes) {
  const asked: { route: string; body: unknown }[] = [];
  vi.stubGlobal("fetch", async (path: string, init?: RequestInit) => {
    const route = `${init?.method ?? "GET"} ${path}`;
    asked.push({ route, body: init?.body ? JSON.parse(init.body as string) : undefined });
    const answer = routes[route] ?? [404, { code: "not_found" }];
    if (answer === "down") throw new TypeError("Failed to fetch");
    return answer[1] === undefined ? new Response(null, { status: answer[0] }) : Response.json(answer[1], { status: answer[0] });
  });
  return asked;
}

export function renderWithService(ui: React.ReactNode, client: Partial<SearchClient> = {}) {
  const queries = makeQueries({ retry: false });
  const view = render(
    <QueryClientProvider client={queries}>
      <SearchClientContext value={client as SearchClient}>{ui}</SearchClientContext>
    </QueryClientProvider>,
  );
  return { ...view, queries };
}

export const ann = { email: "ann@example.com", name: "Ann", picture_url: "", access: "invited" as const };
