"use client";

import { useQuery } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useReducer } from "react";
import { useSearchClient } from "@/api/client";
import { sortHomes } from "@/lib/sort";
import { COOKIES, type PinLabel, type View, workspaceReducer } from "@/lib/workspace-state";
import { MapView } from "@/map-view/map-view";
import { Scorecard } from "@/scorecard/scorecard";
import { Header } from "./header";
import { ResultsBar } from "./results-bar";
import { FirstUse, Loading, NoResults, SearchNotFound, Warnings } from "./states";
import { ViewSwitch } from "./view-switch";

const remember = (name: string, value: string) => {
  document.cookie = `${name}=${value}; path=/; max-age=31536000; samesite=lax`;
};

export function Workspace({ id, view, pinLabel }: { id: string; view: View; pinLabel: PinLabel }) {
  const client = useSearchClient();
  const { data: search } = useQuery({ queryKey: ["search", id], queryFn: () => client.get(id) });
  const [state, dispatch] = useReducer(workspaceReducer, { view, pinLabel, sort: "match", selectedId: null, hotId: null });

  const homes = search?.homes;
  useEffect(() => {
    if (homes) dispatch({ type: "homesChanged", ids: homes.map((home) => home.id) });
  }, [homes]);
  const sorted = useMemo(() => sortHomes(homes ?? [], state.sort), [homes, state.sort]);

  const select = useCallback((homeId: string) => dispatch({ type: "select", id: homeId }), []);
  const hover = useCallback((homeId: string | null) => dispatch({ type: "hover", id: homeId }), []);
  const setView = useCallback((next: View) => {
    remember(COOKIES.view, next);
    dispatch({ type: "setView", view: next });
  }, []);
  const setPinLabel = useCallback((next: PinLabel) => {
    remember(COOKIES.pinLabel, next);
    dispatch({ type: "setPinLabel", pinLabel: next });
  }, []);

  if (search === undefined) return <Loading />;
  if (search === null) return <SearchNotFound />;
  const type = search.criteria.listing_type;
  const bar = homes && (
    <ResultsBar homes={homes} listingType={type} sort={state.sort} onSort={(sort) => dispatch({ type: "setSort", sort })} stacked={state.view === "map"} />
  );
  const shared = homes && {
    homes: sorted,
    listingType: type,
    map: { label: state.pinLabel, onLabel: setPinLabel, hotId: state.hotId, onSelect: select },
    bar,
    selectedId: state.selectedId,
    onPick: select,
    onHover: hover,
  };

  return (
    <div className="flex h-dvh flex-col">
      <Header>
        <ViewSwitch view={state.view} onView={setView} className="max-laptop:hidden" />
      </Header>
      <main className="flex min-h-0 flex-1 flex-col gap-3 laptop:px-6 laptop:pb-3">
        {search.warnings.length > 0 && (
          <div className="px-4 laptop:px-0">
            <Warnings warnings={search.warnings} />
          </div>
        )}
        {!homes && (
          <>
            <h1 className="sr-only">New search</h1>
            <FirstUse />
          </>
        )}
        {homes?.length === 0 && (
          <>
            <div className="px-4 laptop:px-0">{bar}</div>
            <NoResults />
          </>
        )}
        {shared && homes.length > 0 && (state.view === "map" ? <MapView {...shared} /> : <Scorecard {...shared} />)}
      </main>
      <div className="flex border-t px-4 py-2 laptop:hidden">
        <ViewSwitch view={state.view} onView={setView} className="flex-1" />
      </div>
    </div>
  );
}
