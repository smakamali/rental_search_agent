"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect, useReducer } from "react";
import { useSearchClient } from "@/api/client";
import { type PinLabel, type View, workspaceReducer } from "@/lib/workspace-state";
import { Header } from "./header";
import { ResultsBar } from "./results-bar";
import { FirstUse, Loading, NoResults, SearchNotFound, Warnings } from "./states";

export function Workspace({ id, view, pinLabel }: { id: string; view: View; pinLabel: PinLabel }) {
  const client = useSearchClient();
  const { data: search } = useQuery({ queryKey: ["search", id], queryFn: () => client.get(id) });
  const [state, dispatch] = useReducer(workspaceReducer, { view, pinLabel, sort: "match", selectedId: null, hotId: null });

  const homes = search?.homes;
  useEffect(() => {
    if (homes) dispatch({ type: "homesChanged", ids: homes.map((home) => home.id) });
  }, [homes]);

  if (search === undefined) return <Loading />;
  if (search === null) return <SearchNotFound />;
  const type = search.criteria.listing_type;

  return (
    <div className="flex h-dvh flex-col">
      <Header />
      <main className="flex min-h-0 flex-1 flex-col gap-3 px-4 pb-4 laptop:px-6">
        <Warnings warnings={search.warnings} />
        {homes ? (
          <ResultsBar homes={homes} listingType={type} sort={state.sort} onSort={(sort) => dispatch({ type: "setSort", sort })} />
        ) : (
          <h1 className="sr-only">New search</h1>
        )}
        {!homes && <FirstUse />}
        {homes?.length === 0 && <NoResults />}
      </main>
    </div>
  );
}
