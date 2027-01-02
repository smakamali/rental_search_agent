"use client";

import { useQuery } from "@tanstack/react-query";
import { useCallback, useEffect, useLayoutEffect, useMemo, useReducer, useRef, useState } from "react";
import { type SearchView, useSearchClient } from "@/api/client";
import { DetailsPanel } from "@/details/details-panel";
import { useDetails } from "@/details/use-details";
import { sameCriteria, startDraft, summarize } from "@/lib/draft";
import { sortHomes } from "@/lib/sort";
import { useIsLaptop } from "@/lib/use-is-laptop";
import { useTitle } from "@/lib/use-title";
import { COOKIES, PIN_LABELS, type PinLabel, type View, VIEWS, workspaceReducer } from "@/lib/workspace-state";
import { MapView } from "@/map-view/map-view";
import { Scorecard } from "@/scorecard/scorecard";
import { SearchForm } from "@/search-form/search-form";
import { SearchProgress } from "@/search-form/search-progress";
import { failureText } from "./failure-text";
import { Header } from "./header";
import { ResultsBar } from "./results-bar";
import { Expired, Failed, FirstUse, Loading, NoResults, SearchNotFound, Trouble, Warnings } from "./states";
import { useRun } from "./use-run";
import { ViewSwitch } from "./view-switch";

interface Remembered {
  view: View;
  pinLabel: PinLabel;
}

const remember = (name: string, value: string) => {
  document.cookie = `${name}=${value}; path=/; max-age=31536000; samesite=lax`;
};

const remembered = (name: string) => document.cookie.split("; ").find((pair) => pair.startsWith(`${name}=`))?.slice(name.length + 1);

export function Workspace({ id, ...remembered }: { id: string } & Remembered) {
  const client = useSearchClient();
  // Read again each time it opens: it may have changed on another device, or have expired.
  const { data: search, isFetching, isError, refetch } = useQuery({
    queryKey: ["search", id],
    queryFn: () => client.get(id),
    refetchOnMount: "always",
  });
  if (search === undefined) {
    if (!isError || isFetching) return <Loading />;
    return (
      <Trouble title="We could not open your search." onRetry={() => void refetch()}>
        <p className="text-soft">It is still saved. Check your connection and try again.</p>
      </Trouble>
    );
  }
  if (search === null) return <SearchNotFound />;
  return <OpenSearch search={search} current={!isFetching && !isError} {...remembered} />;
}

function OpenSearch({ search, current, view, pinLabel }: { search: SearchView; current: boolean } & Remembered) {
  const { id, homes } = search;
  const wanted = search.asked ?? search.criteria; // a search that did not finish is still in the form
  const type = search.criteria.listing_type; // of the homes shown, whatever the form says by now
  const [state, dispatch] = useReducer(workspaceReducer, { view, pinLabel, sort: "match", selectedId: null, hotId: null });
  const [draft, setDraft] = useState(() => startDraft(wanted));
  // A newer copy of the search fills the form, unless the form has been changed.
  const [filledFrom, setFilledFrom] = useState(wanted);
  if (filledFrom !== wanted) {
    setFilledFrom(wanted);
    if (sameCriteria(draft.criteria, filledFrom)) setDraft(startDraft(wanted));
  }
  useTitle(wanted.cities.length ? summarize(wanted) : "New search");
  const run = useRun(search, current);
  const details = useDetails(id);
  const { openId, open } = details;
  const laptop = useIsLaptop();
  const main = useRef<HTMLElement>(null);

  useEffect(() => {
    if (homes) dispatch({ type: "homesChanged", ids: homes.map((home) => home.id) });
  }, [homes]);
  // The address decides which home is open, and the open home is the selected one.
  useEffect(() => {
    if (openId && homes?.some((home) => home.id === openId)) dispatch({ type: "select", id: openId });
  }, [openId, homes]);
  const sorted = useMemo(() => sortHomes(homes ?? [], state.sort), [homes, state.sort]);

  const select = useCallback((homeId: string) => (openId === null ? dispatch({ type: "select", id: homeId }) : open(homeId)), [openId, open]);
  const hover = useCallback((homeId: string | null) => dispatch({ type: "hover", id: homeId }), []);
  const setView = useCallback((next: View) => {
    remember(COOKIES.view, next);
    dispatch({ type: "setView", view: next });
  }, []);
  const setPinLabel = useCallback((next: PinLabel) => {
    remember(COOKIES.pinLabel, next);
    dispatch({ type: "setPinLabel", pinLabel: next });
  }, []);

  // Next keeps this page, state and all, while another search is open, and the choice may be changed there.
  useLayoutEffect(() => {
    const view = VIEWS.find((value) => value === remembered(COOKIES.view));
    const pinLabel = PIN_LABELS.find((value) => value === remembered(COOKIES.pinLabel));
    if (view) dispatch({ type: "setView", view });
    if (pinLabel) dispatch({ type: "setPinLabel", pinLabel });
  }, []);

  const covered = openId !== null && !laptop; // details fill a phone
  const bar = homes && (
    <ResultsBar
      homes={homes}
      listingType={type}
      sort={state.sort}
      onSort={(sort) => dispatch({ type: "setSort", sort })}
      stacked={state.view === "map" && homes.length > 0}
    />
  );
  const results = homes && {
    homes: sorted,
    listingType: type,
    map: { label: state.pinLabel, onLabel: setPinLabel, hotId: state.hotId, onSelect: select },
    bar,
    selectedId: state.selectedId,
    onHover: hover,
    details,
  };
  const hasNotes = run.stage !== null || run.failure !== null || search.warnings.length > 0;

  return (
    <div className="flex h-dvh flex-col overflow-y-auto [&>*]:shrink-0">
      <Header inert={covered}>
        <ViewSwitch view={state.view} onView={setView} className="max-laptop:hidden" />
      </Header>
      <div inert={covered} className="max-laptop:px-4 max-laptop:pb-2">
        <SearchForm
          laptop={laptop}
          draft={draft}
          onDraft={setDraft}
          view={search}
          running={run.stage !== null}
          onRun={(criteria, action) => {
            void run.start(criteria, action);
            // The button goes once the search is done, so focus would be lost with it.
            if (laptop) main.current?.focus({ preventScroll: true });
          }}
        />
      </div>
      <div className="flex min-h-fit flex-1 laptop:gap-4 laptop:px-6 laptop:pb-3">
        <main ref={main} tabIndex={-1} inert={covered} className="flex min-w-0 flex-1 flex-col gap-2 focus-visible:outline-none">
          <p role="status" className="sr-only">
            {run.news}
          </p>
          {hasNotes && (
            <div className="grid gap-2 px-4 laptop:px-0">
              {run.stage && (
                <SearchProgress
                  stage={run.stage}
                  action={run.action}
                  reconnecting={run.reconnecting}
                  earlier={homes !== null}
                  stopping={run.stopping}
                  onStop={run.stop}
                />
              )}
              {run.failure && <Failed>{failureText(run.failure, run.action, homes !== null)}</Failed>}
              <Warnings warnings={search.warnings} />
            </div>
          )}
          {!homes && (
            <>
              <h1 className="sr-only">New search</h1>
              {!run.stage && (search.expired ? <Expired /> : <FirstUse />)}
            </>
          )}
          {homes?.length === 0 && (
            <>
              <div className="px-4 laptop:px-0">{bar}</div>
              <NoResults />
            </>
          )}
          {results && sorted.length > 0 && (state.view === "map" ? <MapView {...results} onPick={select} /> : <Scorecard {...results} />)}
        </main>
        {openId !== null && <DetailsPanel home={homes?.find((home) => home.id === openId)} onClose={details.close} />}
      </div>
      <div inert={covered} className="sticky bottom-0 z-30 flex border-t bg-white px-4 py-2 laptop:hidden">
        <ViewSwitch view={state.view} onView={setView} className="flex-1" />
      </div>
    </div>
  );
}
